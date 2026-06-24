# World Cup 2026 Sweepstake

A small Flask app that tracks a family/friends World Cup 2026 sweepstake leaderboard, pulling live match results from [football-data.org](https://www.football-data.org/).

## Setup

1. Install dependencies:
   ```
   pip install -r requirements.txt
   ```
2. Copy `.env.example` to `.env` and fill in a [football-data.org](https://www.football-data.org/client/register) API key:
   ```
   FOOTBALL_DATA_API_KEY=your-key-here
   ```
3. Copy `teams.json.example` to `teams.json` and fill in the real participant names and team allocations. This file is gitignored so real names never end up in the repo.
4. Run the app:
   ```
   python app.py
   ```

## Notes

- `teams.json` and `team_allocation.txt` are both gitignored — they hold the real names of participants and are kept local only, since this repo is public.
