# API and credentials setup

**Nothing is required.** The public website, the tests and the optional API server run with no keys, no accounts and no paid services. All data comes from public mirrors (PUDL, NOAA and NASA on AWS, NREL OEDI, OWID on GitHub). Keys below would only let a future scheduled job pull data straight from the original agencies.

| Variable | Service | Register | Cost | What it would add |
|---|---|---|---|---|
| `EIA_API_KEY` | U.S. Energy Information Administration | https://www.eia.gov/opendata/register.php | Free | Same-day EIA-930 refresh instead of PUDL nightly |
| `NOAA_CDO_TOKEN` | NOAA Climate Data Online | https://www.ncdc.noaa.gov/cdo-web/token | Free | More stations, humidity |
| `NREL_API_KEY` | NREL Developer Network | https://developer.nrel.gov/signup/ | Free | NSRDB solar and WIND Toolkit resource, Cambium |
| `GRID_STATUS_API_KEY` | Grid Status | https://www.gridstatus.io/api | Free tier (paid plans not needed) | Real-time ERCOT load and prices |
| `CDS_API_KEY` | Copernicus Climate Data Store | https://cds.climate.copernicus.eu/ | Free | ERA5 reanalysis (wind, solar, humidity) |

The NWS forecast on the Climate scenarios page uses api.weather.gov, which needs no key; the visitor's browser calls it directly.

## Where keys go
1. Copy `.env.example` to `.env` (already in `.gitignore`) and fill in values. Never commit `.env`.
2. For GitHub Actions, add them as repository secrets (Settings → Secrets and variables → Actions), never in workflow files.
3. Never put a key in `site/`: everything there is public JavaScript.

## Optional paid integrations (not used, need Will's approval)
- An LLM API key for a server-side "ask about this plan" assistant (roadmap item 11). Cost depends on use; would need a server (DEPLOYMENT.md) so the key is never in the browser.
- Commercial data (e.g. ERCOT nodal prices from a vendor). Not needed for any current feature.
