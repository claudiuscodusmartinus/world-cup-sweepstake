import json
import os
from datetime import datetime, timedelta

from dotenv import load_dotenv
from flask import Flask, render_template, abort
import requests

load_dotenv()

app = Flask(__name__)

API_KEY = os.environ['FOOTBALL_DATA_API_KEY']
COMPETITION = 'WC'
CACHE_FILE = os.path.join(os.path.dirname(__file__), 'data', 'cache.json')
CACHE_MINUTES = 10

with open(os.path.join(os.path.dirname(__file__), 'teams.json')) as f:
    TEAMS = json.load(f)

# Maps alternate names the API might use -> the name we have in teams.json (lowercase)
ALIASES = {
    "côte d'ivoire": "cote d'ivoire",
    "ivory coast": "cote d'ivoire",
    "cape verde": "cabo verde",
    "cape verde islands": "cabo verde",
    "curaçao": "curacao",
    "korea republic": "south korea",
    "republic of korea": "south korea",
    "czech republic": "czechia",
    "bosnia and herzegovina": "bosnia",
    "bosnia-herzegovina": "bosnia",
    "bosnia & herzegovina": "bosnia",
    "congo dr": "dr congo",
    "democratic republic of congo": "dr congo",
    "united states": "usa",
}


def build_lookup():
    lookup = {}
    for participant, teams in TEAMS.items():
        for team in teams:
            lookup[team.lower().strip()] = participant
    return lookup


TEAM_LOOKUP = build_lookup()


def find_participant(api_name):
    key = api_name.lower().strip()
    if key in TEAM_LOOKUP:
        return TEAM_LOOKUP[key]
    resolved = ALIASES.get(key)
    if resolved:
        return TEAM_LOOKUP.get(resolved)
    return None


def load_cache():
    if not os.path.exists(CACHE_FILE):
        return None
    with open(CACHE_FILE) as f:
        cache = json.load(f)
    age = datetime.now() - datetime.fromisoformat(cache['timestamp'])
    if age >= timedelta(minutes=CACHE_MINUTES):
        return None
    matches = cache['matches']
    # If any finished match still has null scores the API hasn't caught up yet;
    # treat the cache as stale so we re-fetch rather than silently dropping matches.
    if any(m['status'] == 'FINISHED' and m['score']['fullTime']['home'] is None
           for m in matches):
        return None
    return matches


def save_cache(matches):
    os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
    with open(CACHE_FILE, 'w') as f:
        json.dump({'timestamp': datetime.now().isoformat(), 'matches': matches}, f)


def fetch_matches():
    cached = load_cache()
    if cached is not None:
        return cached
    resp = requests.get(
        f'https://api.football-data.org/v4/competitions/{COMPETITION}/matches',
        headers={'X-Auth-Token': API_KEY},
        timeout=10,
    )
    resp.raise_for_status()
    matches = resp.json()['matches']
    save_cache(matches)
    return matches


def parse_match(match):
    """Return (home_goals, away_goals, result) for a finished match, or None if not ready."""
    if match['status'] != 'FINISHED':
        return None

    duration = match['score'].get('duration', 'REGULAR')
    full_home = match['score']['fullTime']['home']
    full_away = match['score']['fullTime']['away']
    if full_home is None or full_away is None:
        return None

    et = match['score'].get('extraTime') or {}
    et_home = et.get('home')
    et_away = et.get('away')

    if duration == 'PENALTY_SHOOTOUT':
        # fullTime includes penalty goals; use regularTime + extraTime instead
        reg = match['score'].get('regularTime') or {}
        home_goals = (reg.get('home') or 0) + (et_home or 0)
        away_goals = (reg.get('away') or 0) + (et_away or 0)
        result = 'DRAW'
    elif duration == 'EXTRA_TIME':
        reg = match['score'].get('regularTime') or {}
        reg_home = reg.get('home')
        reg_away = reg.get('away')
        if reg_home is not None:
            # extraTime is ET-only goals; add to regularTime for total
            home_goals = reg_home + (et_home or 0)
            away_goals = reg_away + (et_away or 0)
        else:
            # regularTime absent; fullTime for EXTRA_TIME is cumulative 90+ET
            home_goals = full_home
            away_goals = full_away
        result = 'HOME_WIN' if home_goals > away_goals else 'AWAY_WIN'
    else:
        home_goals = full_home
        away_goals = full_away
        if home_goals > away_goals:
            result = 'HOME_WIN'
        elif away_goals > home_goals:
            result = 'AWAY_WIN'
        else:
            result = 'DRAW'

    return home_goals, away_goals, result, duration


KNOCKOUT_STAGES = {
    'LAST_32', 'LAST_16', 'QUARTER_FINALS',
    'SEMI_FINALS', 'THIRD_PLACE', 'FINAL',
}


def normalize(api_name):
    if not api_name:
        return None
    key = api_name.lower().strip()
    return ALIASES.get(key, key)


def get_eliminated_teams(matches):
    """Return set of normalised team names that are out of the tournament."""
    group_teams = set()
    group_total = group_done = 0
    knockout_participants = set()
    knockout_losers = set()

    for m in matches:
        stage = m.get('stage', '')
        home = normalize(m['homeTeam']['name'])
        away = normalize(m['awayTeam']['name'])

        if stage == 'GROUP_STAGE':
            if home: group_teams.add(home)
            if away: group_teams.add(away)
            group_total += 1
            if m['status'] == 'FINISHED':
                group_done += 1

        elif stage in KNOCKOUT_STAGES:
            if home: knockout_participants.add(home)
            if away: knockout_participants.add(away)
            if m['status'] == 'FINISHED':
                # Use score.winner — correctly identifies the winner even after penalties
                winner = m['score'].get('winner')
                if winner == 'HOME_TEAM' and away:
                    knockout_losers.add(away)
                elif winner == 'AWAY_TEAM' and home:
                    knockout_losers.add(home)

    eliminated = set()

    # Group stage: only mark non-qualifiers once every group match is finished
    # and knockout fixtures exist to tell us who got through
    if group_total > 0 and group_done == group_total and knockout_participants:
        for team in group_teams:
            if team not in knockout_participants:
                eliminated.add(team)

    # Knockout: losers are out immediately
    eliminated.update(knockout_losers)
    return eliminated


def calculate_leaderboard(matches):
    scores = {p: {'points': 0, 'wins': 0, 'draws': 0, 'goals': 0} for p in TEAMS}

    for match in matches:
        parsed = parse_match(match)
        if parsed is None:
            continue

        home_goals, away_goals, result, _ = parsed
        home_p = find_participant(match['homeTeam']['name'])
        away_p = find_participant(match['awayTeam']['name'])

        if home_p:
            scores[home_p]['goals'] += home_goals
            scores[home_p]['points'] += home_goals
        if away_p:
            scores[away_p]['goals'] += away_goals
            scores[away_p]['points'] += away_goals

        if result == 'HOME_WIN':
            if home_p:
                scores[home_p]['wins'] += 1
                scores[home_p]['points'] += 3
        elif result == 'AWAY_WIN':
            if away_p:
                scores[away_p]['wins'] += 1
                scores[away_p]['points'] += 3
        else:
            if home_p:
                scores[home_p]['draws'] += 1
                scores[home_p]['points'] += 1
            if away_p:
                scores[away_p]['draws'] += 1
                scores[away_p]['points'] += 1

    eliminated = get_eliminated_teams(matches)

    rows = []
    for p, s in scores.items():
        teams_info = [
            {'name': t, 'active': normalize(t) not in eliminated}
            for t in TEAMS[p]
        ]
        player_active = any(t['active'] for t in teams_info)
        rows.append({'name': p, 'teams_info': teams_info, 'player_active': player_active, **s})

    rows.sort(key=lambda x: (x['points'], x['wins'], x['goals']), reverse=True)

    for i, row in enumerate(rows):
        if i == 0 or row['points'] < rows[i - 1]['points']:
            row['rank'] = i + 1
        else:
            row['rank'] = rows[i - 1]['rank']

    return rows


def get_player_matches(participant, matches):
    """Return each finished match involving this participant's teams, with points breakdown."""
    rows = []

    for match in matches:
        parsed = parse_match(match)
        if parsed is None:
            continue

        home_goals, away_goals, result, duration = parsed
        home_name = match['homeTeam']['name']
        away_name = match['awayTeam']['name']
        home_p = find_participant(home_name)
        away_p = find_participant(away_name)

        if home_p != participant and away_p != participant:
            continue

        suffix = ' (AET)' if duration == 'EXTRA_TIME' else (' (pens)' if duration == 'PENALTY_SHOOTOUT' else '')
        date_str = datetime.fromisoformat(match['utcDate'].replace('Z', '+00:00')).strftime('%d %b')

        # Build one row per team this participant owns in the match (usually one, but
        # two if they happen to own both sides).
        sides = []
        if home_p == participant:
            sides.append((home_name, away_name, home_goals, away_goals, True))
        if away_p == participant:
            sides.append((away_name, home_name, away_goals, home_goals, False))

        for their_team, opponent, their_goals, opp_goals, is_home in sides:
            if (is_home and result == 'HOME_WIN') or (not is_home and result == 'AWAY_WIN'):
                outcome, bonus = 'W', 3
            elif result == 'DRAW':
                outcome, bonus = 'D', 1
            else:
                outcome, bonus = 'L', 0

            rows.append({
                'date': date_str,
                'their_team': their_team,
                'opponent': opponent,
                'their_goals': their_goals,
                'opp_goals': opp_goals,
                'suffix': suffix,
                'outcome': outcome,
                'goal_pts': their_goals,
                'bonus_pts': bonus,
                'total_pts': their_goals + bonus,
            })

    rows.sort(key=lambda x: x['date'])
    return rows


@app.route('/')
def index():
    error = None
    leaderboard = []
    finished = total = 0
    updated = None

    try:
        matches = fetch_matches()
        leaderboard = calculate_leaderboard(matches)
        finished = sum(1 for m in matches if m['status'] == 'FINISHED')
        total = len(matches)
        updated = datetime.now().strftime('%d %b %Y, %H:%M')
    except Exception as e:
        error = str(e)

    return render_template(
        'index.html',
        leaderboard=leaderboard,
        finished=finished,
        total=total,
        updated=updated,
        error=error,
    )


@app.route('/player/<name>')
def player(name):
    if name not in TEAMS:
        abort(404)

    error = None
    player_matches = []
    total_pts = 0
    updated = None

    try:
        matches = fetch_matches()
        player_matches = get_player_matches(name, matches)
        total_pts = sum(m['total_pts'] for m in player_matches)
        updated = datetime.now().strftime('%d %b %Y, %H:%M')
    except Exception as e:
        error = str(e)

    return render_template(
        'player.html',
        name=name,
        teams=TEAMS[name],
        player_matches=player_matches,
        total_pts=total_pts,
        updated=updated,
        error=error,
    )


if __name__ == '__main__':
    app.run(debug=True)
