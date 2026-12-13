# QuizFlow

**Teach a topic. Test understanding. Identify learning gaps.**

QuizFlow helps independent trainers and coaching institutes turn a Claude conversation into a graded multiple-choice assessment. Trainers review the questions before sharing a link. Students need only a name and a browser. Training teams and educators can see which topics to revisit and export results without copying responses into a spreadsheet.

## How it works

1. Claude generates questions and calls the `create_quiz` tool through the Model Context Protocol (MCP).
2. QuizFlow validates the questions and saves a private draft. The trainer can edit the wording, topic labels, options and answer key.
3. The trainer publishes the assessment and shares the student link. Publishing locks the questions for consistent scoring.
4. Django grades submissions on the server. Students see their own score and suggestions for practice. Trainers can inspect class results, expand difficult questions and download a CSV.

The assessment stays available after the chat ends. QuizFlow makes no AI inference calls and requires no AI API keys.

## Reading results

- **Topics** are optional. Give related questions the same short label (up to 60 characters). Spaces and capitalization are normalized for grouping. Missing labels appear under **General**, which is excluded from revision suggestions.
- **Class performance** counts every submission, including older scores. Percentages are shown to at most one decimal place. A dash means no score is available.
- **Accuracy** is correct answers divided by recorded answers. A topic with two questions and five complete submissions has ten answer opportunities. Expand a question to see counts and all ties for the most common incorrect choice.
- **Topics to revisit** lists up to three classified topics with the lowest accuracy. Below 50% suggests revision, 50% to below 80% suggests practice, and 80% or higher is strong. Python applies these rules before rounding. Fewer than five detailed submissions trigger an early-results notice.
- **Student receipts** show the score, percentage, correct and incorrect totals and any classified topics with missed questions. Keep receipt links private. Anyone with a receipt link can view that result.
- **Export CSV** downloads one row per submission with the assessment, name, score, total marks, percentage, correct and incorrect counts, date, time and timezone. The file uses UTF-8 with a BOM and Indian Standard Time. Store it securely. Only the assessment owner can access the report and export.

## Trainer accounts

Select **Create account** on the sign-in page. Choose a username, email and password. After registration, QuizFlow opens your own dashboard. Copy your private MCP URL there and connect it to your Claude account. Students only need the published quiz link.

Email format is checked but inbox ownership is unverified. Signup allows ten attempts per client address per ten minutes in each server process. For larger deployments, configure shared rate limiting and verify proxy client addresses.

## Deploy on Render

### Updating an existing service

1. Record the current deployed revision and take a restorable PostgreSQL backup. Keep the same service, database, secret key and trainer credentials. Check whether a push to the connected branch triggers an automatic deployment.
2. Deploy the approved revision. The existing startup script applies `quizzes.0002_attempt_answers` before Uvicorn starts. It adds one nullable JSON column. Each new submission stores selected letters in published question order. Older submissions keep their scores and have no recorded answers. The report displays detailed coverage and excludes those older rows from question and topic metrics.
3. Verify the health check, a previous login, quiz and receipt, then use the existing Claude connector to create a tagged draft. Publish, submit and check the report and CSV.
4. If checks fail, redeploy the previous application revision against the same database. Leave the nullable column in place to preserve recorded answers. The previous application can write score-only rows. Avoid editing tagged drafts on the previous version because it may discard labels. Investigate failures before considering any data restore.

### New installation

1. In [Render](https://dashboard.render.com/), create a Blueprint from the repository’s `main` branch. Review the web service and PostgreSQL database defined in [render.yaml](render.yaml) and confirm the plans before deploying.
2. Set `TRAINER_PASSWORD` to a unique random password of at least 16 characters. Once the service is live, open its HTTPS address and sign in as `trainer`.

The Blueprint uses Python 3.12.12 and installs [requirements.txt](requirements.txt). On startup, [start.sh](start.sh) applies migrations, creates the initial trainer and starts Uvicorn on the assigned port. Check that `/login/` returns HTTP 200.

Both services use [Render's free plans](https://render.com/docs/free). The web service may sleep after 15 idle minutes. The free PostgreSQL database expires 30 days after creation. Export any data you need before expiry.

## Connect Claude

1. Expand **Create a quiz with Claude** on the dashboard and select **Copy MCP URL**. Anyone with this private URL can create drafts. Keep it out of public repositories, screenshots and logs.
2. In Claude’s connector settings, add a custom connector named QuizFlow. Paste the full HTTPS URL and enable the connector in a chat. Use a publicly reachable HTTPS endpoint on port 443. See [Claude's remote connector guide](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp) for setup and plan limits.
3. Try the prompt below, approve the tool call, then refresh the dashboard.

> Use QuizFlow to create a three-question beginner quiz about Python loops. Provide four distinct choices per question and the correct letter A, B, C or D.

For a report with grouped topics, try this prompt.

> Create Python Fundamentals with two questions on Variables, one on Loops and two on Functions. Give each question four distinct choices, a correct letter and the matching topic label. Save it once using QuizFlow.

To check the student experience, publish the reviewed draft and open its student link in a private window. Submit a sample response and compare the score with the trainer’s **Results** page.

## Hosting configuration

| Variable | Use |
| --- | --- |
| TRAINER_PASSWORD | Supply a random value of at least 16 characters when creating the Blueprint. Changing this variable later does not reset an existing password. |
| TRAINER_USERNAME | Defaults to `trainer`. |
| SECRET_KEY | Generated by the Blueprint. Keep stable to preserve connector URLs and sessions. |
| DATABASE_URL | Linked from quizflow-db. Local default is db.sqlite3. |
| RENDER_EXTERNAL_HOSTNAME | Render supplies the public hostname. APP_HOST overrides it for another trusted host. |
| PYTHON_VERSION, PORT | Blueprint pins Python. Render supplies the listening port. |

For other hosts, set `APP_HOST` to the public hostname without the scheme or path. Supply a persistent PostgreSQL URL, a long random secret key and the initial trainer password. Install the requirements and run `sh start.sh` behind a trusted HTTPS proxy that forwards `Host` and sets `X-Forwarded-Proto`. Keep the application port private and exclude connector paths from access logs.

Changing a trainer's password revokes their connector URL. Use `python manage.py changepassword trainer` in a trusted environment connected to the deployed database, then copy the new URL and reconnect Claude.

## Windows local setup

Use Python 3.12 or 3.14. Open PowerShell in the QuizFlow folder containing manage.py. Skip venv creation if it exists. Use a shell without production environment variables.

~~~powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe manage.py migrate
.\venv\Scripts\python.exe -m uvicorn config.asgi:application --no-access-log --lifespan on
~~~

Open http://127.0.0.1:8000/ and sign in or create a local trainer account. Use Uvicorn to serve both Django and MCP. Local development defaults to SQLite. Production uses PostgreSQL. The local settings are for loopback only.

## Test the complete flow without Claude

Use a fresh PowerShell session. The smoke test starts its own loopback servers, migrates a temporary SQLite database, creates disposable trainers and stops the servers. It ignores your application database. Beautiful Soup is only needed for testing.

~~~powershell
$p = ".\venv\Scripts\python.exe"
& $p -m pip install beautifulsoup4
& $p -m pip check
& $p manage.py check
& $p manage.py makemigrations --check --dry-run
& $p manage.py migrate --plan
& $p manage.py test
& $p smoke.py
~~~

The smoke test upgrades a disposable previous-schema database and verifies historical links, login and scores. The official MCP client creates both untagged and tagged assessments. HTTP checks cover editing, publishing, scoring, retries, analytics, CSV, trainer isolation, restart persistence and connector revocation. A real Claude account requires a separate HTTPS check.

## Troubleshooting

- If the connector times out, wake the service, verify /login/ and retry. Use Uvicorn with lifespan enabled. Django runserver serves only the web pages.
- For an unavailable tool, verify the full private URL, enable QuizFlow in chat and reconnect after a password or secret change. Treat this URL like a password. Avoid logging request paths at the proxy.
- For HTTP 400, 403 or 421, check the public hostname and trusted proxy forwarding of Host and X-Forwarded-Proto. Keep host, origin and CSRF checks enabled.
- If startup fails, check the trainer password length, linked database status and migration logs. Avoid printing environment variables. On Windows, local SQLite needs no PostgreSQL binaries.

## Architecture

Uvicorn serves Django and the official Python MCP SDK in one ASGI application. MCP uses Streamable HTTP. The templates include CSS and clipboard JavaScript inline, so deployment requires no separate static asset build.

- [config/asgi.py](config/asgi.py) routes the private MCP URL to the one create_quiz tool. The tool can only save drafts. All other pages go to Django.
- [quizzes/schema.py](quizzes/schema.py) validates 1–30 questions, four distinct options per question, and correct letters. A trainer must check factual accuracy.
- [quizzes/models.py](quizzes/models.py) stores quizzes and scored attempts. [quizzes/views.py](quizzes/views.py) checks ownership, locks publication, and grades answers. Refreshing the receipt does not create another attempt.
- [templates/](templates/) contains sign-in and the four screens. base.html holds shared styling and the copy button.

## Limitations

QuizFlow is designed for low-stakes practice. A single question or a small sample may not represent a whole topic. Historical scores cannot reveal which options were chosen. Students enter their own names and can try again with a fresh form. Use fictional names in shared test accounts. Before wider rollout, add abuse limits at the host and agree a retention policy with trainers.
