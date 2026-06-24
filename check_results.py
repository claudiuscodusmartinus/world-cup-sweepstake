import requests
from app import API_KEY, find_participant, parse_match

resp = requests.get(
    'https://api.football-data.org/v4/competitions/WC/matches',
    headers={'X-Auth-Token': API_KEY},
    timeout=10,
)
matches = resp.json()['matches']

finished = [m for m in matches if m['status'] == 'FINISHED']
print(f"Finished matches: {len(finished)}\n")
for m in finished:
    home = m['homeTeam']['name']
    away = m['awayTeam']['name']
    parsed = parse_match(m)
    if parsed:
        hg, ag, result, duration = parsed
        home_p = find_participant(home)
        away_p = find_participant(away)
        print(f"  {home} {hg}-{ag} {away}  [{result}]  ({home_p} vs {away_p})")
    else:
        print(f"  {home} vs {away}  *** score not available ***")
