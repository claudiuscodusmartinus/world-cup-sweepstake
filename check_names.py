import requests
from app import ALIASES, TEAMS, API_KEY

our_names = {t.lower().strip() for teams in TEAMS.values() for t in teams}

resp = requests.get(
    'https://api.football-data.org/v4/competitions/WC/matches',
    headers={'X-Auth-Token': API_KEY},
    timeout=10,
)
matches = resp.json()['matches']

api_names = {m['homeTeam']['name'] for m in matches} | {m['awayTeam']['name'] for m in matches}
api_names.discard(None)

print(f"API has {len(api_names)} teams, we have {len(our_names)} teams\n")

unmatched = []
for api_name in sorted(api_names):
    key = api_name.lower().strip()
    if key in our_names:
        continue
    resolved = ALIASES.get(key)
    if resolved and resolved in our_names:
        print(f"  ALIAS OK:  '{api_name}'  ->  '{resolved}'")
        continue
    unmatched.append(api_name)

if unmatched:
    print(f"\nNO MATCH FOUND for {len(unmatched)} API team(s):")
    for n in unmatched:
        print(f"  '{n}'  (bytes: {n.encode()})")
else:
    print("\nAll API team names matched successfully.")
