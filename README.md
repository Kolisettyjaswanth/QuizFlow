# QuizFlow

**Teach a topic. Test understanding. Identify learning gaps.**

[Open QuizFlow](https://quizflow-86xg.onrender.com/)

QuizFlow turns questions from a trainer’s Claude conversation into a graded assessment. Independent trainers, coaching institutes and training teams can review a draft, share one link and see what to teach again without copying questions into a form or tallying answers in a spreadsheet.

## Run an assessment

1. **Connect your account.** Select **Create account** on the sign-in page. On your dashboard, expand **Create a quiz with Claude** and select **Copy MCP URL**. This private URL lets its holder create drafts in your workspace. Share only the student link with your class.
2. **Create a draft.** In Claude’s connector settings, add a custom connector called QuizFlow, paste the full private HTTPS URL and enable it in a chat. Use the prompt below, approve the `create_quiz` call and refresh your dashboard.
3. **Review and publish.** Check factual accuracy, wording, choices, correct answers and topics. Save the draft or publish it. Publishing locks the questions and answer key so all submissions use the same marking scheme.
4. **Share the student link.** Students open it in a browser, enter a name, select one answer per question and submit without registering. They receive a score and, where available, topics to practise. The assessment stays online after Claude closes.
5. **Plan the next class.** Open **Results & link**. Review the weakest topics, expand a question to inspect common mistakes, or select **Export CSV** for your records.

### Example Claude prompt

> Use QuizFlow to save one Python basics quiz with two questions each on Variables, Loops and Functions. Include four distinct choices, the correct letter A–D and the matching topic on each question. Include one short code example.

Claude connects from the cloud and needs a public HTTPS endpoint on port 443. A local server works for SDK tests. See [Claude’s remote connector guide](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp) for account limits and setup.

## How topics and results work

**Topic labels.** A draft accepts 1–30 questions. Each has a prompt, four choices in A–D order, a correct letter and an optional topic of up to 60 characters. Use the same short label for related questions.

On MCP import, QuizFlow can extract a leading label such as `[Loops] What does this print?` when the topic is missing, blank or `General`. A specific explicit topic wins and keeps the prompt intact. The rule reads the prefix literally and does not infer the subject. Check bracketed programming expressions during review. Existing questions and manual edits are never automatically relabelled.

**Class results.** Every submission contributes to the count, average, highest and lowest percentages. A dash means no score is available. Each question is worth one point. Older score-only records appear in results and exports but contribute no question or topic data. The report shows how many submissions have complete answers.

**Learning gaps.** Topic grouping ignores case and repeated spaces. Accuracy divides correct choices by recorded answer opportunities. Two questions answered on five complete submissions give ten opportunities. A topic with two correct answers out of ten has 20% accuracy. Expand its questions to see which incorrect choices were most common, including ties, before deciding what to explain again.

| Accuracy before rounding | Report label | Suggested action |
| --- | --- | --- |
| Below 50% | Needs revision | Review the concept and work through an example |
| 50% to below 80% | Needs practice | Give the class another exercise |
| 80% or higher | Strong | Check the sample size before moving on |

**Topics to revisit** shows up to three priorities, weakest first. Unclassified `General` questions are excluded from suggestions. A warning flags reports with one to four detailed submissions. One question or a small sample may give an incomplete picture.

**CSV export.** The owner can download a UTF-8 CSV with a byte order mark for Excel. Each row includes the assessment, student name, score, total marks, percentage, correct and incorrect counts, date, time and Indian Standard Time zone. Formula-like names and titles are escaped.

## Architecture

The trainer’s own Claude account generates content. QuizFlow uses the official Python Model Context Protocol (MCP) SDK over Streamable HTTP. Its only tool, `create_quiz`, saves a private draft. Django handles publishing and scoring. Plain Python calculates learning insights. The application makes no AI inference calls and needs no AI API keys.

~~~mermaid
flowchart LR
    C[Trainer in Claude] -->|create_quiz via MCP| A[Uvicorn / ASGI]
    T[Trainer browser] -->|Review and publish| A
    S[Student browser] -->|Submit answers| A
    A --> D[Django and Python scoring]
    D <--> DB[(SQLite or PostgreSQL)]
~~~

| Location | Responsibility |
| --- | --- |
| [config/asgi.py](config/asgi.py), [connector.py](quizzes/connector.py) | Route the private connector and identify the trainer |
| [schema.py](quizzes/schema.py), [models.py](quizzes/models.py) | Validate drafts and persist quizzes and submissions |
| [views.py](quizzes/views.py), [signup.py](quizzes/signup.py) | Registration, permissions, publication, grading and CSV |
| [insights.py](quizzes/insights.py) | Question counts, topic accuracy and feedback |
| [templates/](templates/) | Django HTML templates with inline CSS and JavaScript |
| [smoke.py](smoke.py) | Isolated HTTP, MCP, migration and restart checks |

## Local setup on Windows

Use Python 3.12 or 3.14 and PowerShell in the directory containing `manage.py`. Start with a shell free of hosted database and service settings. Skip the first command if `venv` already exists.

~~~powershell
python -m venv venv
$p = ".\venv\Scripts\python.exe"
& $p -m pip install -r requirements.txt
& $p manage.py migrate
& $p -m uvicorn config.asgi:application --host 127.0.0.1 --port 8000 --lifespan on --no-access-log
~~~

Open [localhost](http://127.0.0.1:8000/) and register or sign in. Local development uses `db.sqlite3`. Use Uvicorn for both Django and MCP. Django’s development server alone does not start the MCP transport.

### Tests

Run these in a local PowerShell session. Beautiful Soup is only needed for the smoke test.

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

The smoke test starts its own loopback servers and disposable SQLite database. It verifies a previous-schema upgrade, trainer isolation, SDK tool discovery, tagged and untagged drafts, editing, scoring, retries, analytics, CSV, persistence and connector revocation. A live Claude connection requires a separate check.

## Hosting and deployment

For a new installation, create a [Render Blueprint](https://dashboard.render.com/) from the repository and review [render.yaml](render.yaml). Supply a unique initial password. Render installs [requirements.txt](requirements.txt) and runs `sh start.sh`. The [startup script](start.sh) applies migrations, creates the initial trainer if missing and starts Uvicorn. Verify `/login/` returns HTTP 200.

| Environment variable | Configuration |
| --- | --- |
| `TRAINER_USERNAME`, `TRAINER_PASSWORD` | Initial account, default username `trainer`. Use a random password of at least 16 characters. Changing the variable does not reset an existing password. |
| `SECRET_KEY` | Generated by the Blueprint. Keep stable to preserve connector URLs and sessions. |
| `DATABASE_URL` | Linked PostgreSQL connection on Render. Keep the existing database on updates. |
| `RENDER_EXTERNAL_HOSTNAME`, `APP_HOST` | Render provides the hostname. For other hosts set `APP_HOST` to the public hostname without a scheme or path. |
| `PYTHON_VERSION`, `PORT` | Blueprint pins Python 3.12.12. Render supplies the listening port. |

For other hosts, put the application behind a trusted HTTPS proxy that forwards `Host` and sets `X-Forwarded-Proto`. Keep the application port private. Exclude connector and receipt paths from logs.

The configured [free Render plans](https://render.com/docs/free) have limits. The web service can sleep after 15 idle minutes and free PostgreSQL expires 30 days after creation. Plan for database expiry and back up important data.

**Updating an existing service.** Record the deployed revision, take a restorable database backup and check automatic deployment settings before pushing. Migration `0002_attempt_answers` adds a nullable JSON column for selections in published question order. Verify an existing quiz and receipt, then test a fresh Claude draft, submission and export. If necessary, redeploy the previous code against the same database. Leave the column in place to preserve answers. Older code may discard topic labels when saving drafts.

## Privacy and limitations

- Keep private connector URLs out of screenshots and public repositories. To revoke a link, change the trainer password with `python manage.py changepassword USERNAME` in a trusted environment connected to the correct database. Reconnect Claude using the new URL.
- Anyone with a receipt link can see that submission. Keep receipts and downloaded student data private. Use fictional names in shared test accounts.
- QuizFlow is for low-stakes practice. Names are self-reported, and a fresh form permits another attempt. One person can account for several submissions.
- Email ownership is unverified. Signup is limited to ten attempts per client address per ten minutes in each process. Before wider rollout, review proxy addresses, shared rate limits and data retention.
