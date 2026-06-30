import app

matches = app.fetch_matches()
finished = [m for m in matches if m['status'] == 'FINISHED']

print(f'Finished matches: {len(finished)}')
for m in finished:
    parsed = app.parse_match(m)
    if parsed:
        hg, ag, result, duration = parsed
        home = m['homeTeam']['name']
        away = m['awayTeam']['name']
        print(f'  [{duration[:3]}] {home} {hg}-{ag} {away}  ({result})')
    else:
        print(f'  *** score missing: {m["homeTeam"]["name"]} vs {m["awayTeam"]["name"]}')

print()
eliminated = app.get_eliminated_teams(matches)
print(f'Eliminated: {len(eliminated)} teams')
for t in sorted(eliminated):
    print(f'  {t}')
