import app

matches = app.fetch_matches()

shootouts = [m for m in matches if m['score'].get('duration') == 'PENALTY_SHOOTOUT']
print('Penalty shootout goal counts:')
for m in shootouts:
    hg, ag, result, _ = app.parse_match(m)
    home = m['homeTeam']['name']
    away = m['awayTeam']['name']
    print(f'  {home} {hg}-{ag} {away}  (result={result})')

print()
eliminated = app.get_eliminated_teams(matches)
print(f'Eliminated: {len(eliminated)} teams')
for t in sorted(eliminated):
    print(f'  {t}')
