# Guest Post Scout

[![tests](https://github.com/mrttkan/guest-post-scout/actions/workflows/tests.yml/badge.svg)](https://github.com/mrttkan/guest-post-scout/actions/workflows/tests.yml)

You have a list of blogs that might publish your article and a fixed budget. Which ones are worth it?

Guest Post Scout checks each site, scores it from 0 to 100, picks the best set that fits your budget, and shows
everything in a spreadsheet and a private web report. After publication it checks that your links are still there.

![Report overview](docs/overview.png)

*All sites, people and prices in the screenshots are fictional example data.*

## Try it in a minute

Needs Python 3.12 or newer.

```bash
git clone https://github.com/mrttkan/guest-post-scout
cd guest-post-scout
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e .
python -m scout demo
```

Open <http://127.0.0.1:8000/#demo>. The demo reads [`examples/`](examples) and contacts no external site.

## Who it is for

- Small companies and freelancers buying or pitching a handful of guest posts
- Agencies that need to show a client why a site was chosen or rejected
- Anyone who wants only the link checker or the article checker; each command works alone

It does **not** find sites for you, send emails or make payments. You bring the list; it helps you decide.

## Commands

| Command | What it does |
|---|---|
| `scout enrich` | Visits each site: last post date, "write for us" page, off-topic keywords (casino, CBD…), outbound-link ratio, language |
| `scout score` | Scores every site and builds the shortlist. `--budget 500` and `--accept card,paypal` set your limits |
| `scout export` | Writes an Excel file with scores, shortlist and method |
| `scout guard` | Checks an article: links only to `--target`, no `--ban` names, not copied from your source texts |
| `scout monitor` | Checks published pages: is the link to `--target` still there, and what is its `rel` |
| `scout demo` | Builds and serves the example report |

![Candidate table with scores and reject reasons](docs/candidates.png)

## Use your own data

Copy the files in [`examples/`](examples) and edit them:

- `candidates.csv`: one row per site, with traffic, price and payment methods you looked up yourself
- `labels.json`: topic fit and spam suspicion from 0 to 5, each with a reason. Write it by hand or with an LLM; it is validated
- `outreach.json`: optional, the offers you asked for and the replies

```bash
mkdir -p data
cp examples/candidates.csv examples/labels.json examples/outreach.json data/
# edit the copies, then:
python -m scout enrich --candidates data/candidates.csv --out data/signals.json
python -m scout score --candidates data/candidates.csv --signals data/signals.json \
  --labels data/labels.json --budget 300 --accept card,paypal --out data/scored.json
python -m scout export --scored data/scored.json --out data/scores.xlsx
```

## How the score works

| Topic fit | Traffic | Low spam risk | Price | Link type | Permanence |
|---|---|---|---|---|---|
| 30% | 20% | 20% | 15% | 7.5% | 7.5% |

- **Rejected:** the site sells posts on any topic, takes none of your payment methods, is a LinkedIn author with
  fewer than 200 connections, or you filled in `reject_reason`.
- **Penalised:** no new post for 180 days, or falling traffic.
- **Unknown values** are never guessed. They score low and reduce the confidence rating.

Change the weights in [`scout/weights.yaml`](scout/weights.yaml).

## Host the report

`api/` is a small read-only FastAPI app; [`deploy/`](deploy) has a Dockerfile, Compose file and Caddy example.

- Set `SCOUT_TOKEN` to a long random value and share `https://your-host/#<token>`. Browsers do not send the part
  after `#` to the server, so the token stays out of access logs.
- Strict Content Security Policy, a per-IP rate limit and no third-party requests.
- The container runs as a non-root user with a read-only filesystem and no Linux capabilities.

## Paid links

Google asks for paid links to be marked `rel="sponsored"` or `rel="nofollow"`; see its
[spam policies](https://developers.google.com/search/docs/essentials/spam-policies#link-spam). The default weights give
`dofollow` links a small bonus. If you pay for placements, set `link` to 0 in the weights and raise another one.

## Development

```bash
pip install -e .[dev]
pytest        # no network access needed
```

Built with AI coding agents (Claude Code, OpenAI Codex, Gemini) and reviewed by a person.

## License

[MIT](LICENSE). The bundled Archivo font is under the [SIL Open Font License](api/static/OFL.txt).
