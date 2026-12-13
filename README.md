# QuizFlow

QuizFlow helps independent trainers and coaching institutes turn a Claude conversation into a graded multiple-choice assessment. Trainers review the questions before sharing a link. Students need only a name and a browser.

## How it works

1. Claude generates questions and calls the `create_quiz` tool through the Model Context Protocol (MCP).
2. QuizFlow validates the questions and saves a private draft. The trainer can edit the wording, options and answer key.
3. The trainer publishes the assessment and shares the student link. Publishing locks the questions for consistent scoring.
4. Django grades submissions on the server. Each student sees their score, and the trainer sees all submissions.

The assessment stays available after the chat ends. QuizFlow makes no AI inference calls and requires no AI API keys.

## Deploy on Render

1. In [Render](https://dashboard.render.com/), create a Blueprint from the repository’s `main` branch. Review the web service and PostgreSQL database defined in [render.yaml](render.yaml) and confirm the plans before deploying.
2. Set `TRAINER_PASSWORD` to a unique random password of at least 16 characters. Once the service is live, open its HTTPS address and sign in as `trainer`.

## Connect Claude

1. Expand **Create a quiz with Claude** on the dashboard and select **Copy MCP URL**. Anyone with this private URL can create drafts. Keep it out of public repositories, screenshots and logs.
2. In Claude’s connector settings, add a custom connector named QuizFlow. Paste the full HTTPS URL and enable the connector in a chat. A local address will not work with cloud Claude.
3. Try the prompt below, approve the tool call, then refresh the dashboard.

> Use QuizFlow to create a three-question beginner quiz about Python loops. Provide four distinct choices per question and the correct letter A, B, C or D.

To check the student experience, publish the reviewed draft and open its student link in a private window. Submit a sample response and compare the score with the trainer’s **Results** page.

## Hosting configuration

For other hosting, set APP_HOST to the hostname without https:// or a slash, DATABASE_URL to a persistent PostgreSQL URL, SECRET_KEY to a long random value and TRAINER_PASSWORD as above. Install requirements.txt and run sh start.sh behind a trusted HTTPS proxy that sets X-Forwarded-Proto. Keep the application port private. Avoid logging connector URLs. The bootstrap command creates the trainer only once. To rotate the password and revoke the previous connector URL, run python manage.py changepassword trainer on the host and reconnect Claude.

## Windows local setup

Open PowerShell in the QuizFlow folder containing manage.py. If venv already exists, skip the first command.

~~~powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe manage.py migrate
.\venv\Scripts\python.exe manage.py createsuperuser --username trainer
.\venv\Scripts\python.exe -m uvicorn config.asgi:application --no-access-log
~~~

Choose a local password when prompted. Open http://127.0.0.1:8000/ and sign in. Use Uvicorn to serve both Django and MCP. Local development defaults to SQLite. Production uses PostgreSQL. The local settings are for loopback only.

## Test the complete flow without Claude

In another PowerShell terminal in the same folder, with the local server running and a disposable trainer account, run the following. This test publishes one example quiz and one simulated result.

~~~powershell
.\venv\Scripts\python.exe manage.py test
.\venv\Scripts\python.exe -m pip install beautifulsoup4
$env:TEST_USER = "trainer"
$env:TEST_PASS = (Get-Credential -UserName trainer -Message "Local trainer password").GetNetworkCredential().Password
.\venv\Scripts\python.exe smoke.py
Remove-Item Env:TEST_PASS
~~~

## Where the logic lives

- config/asgi.py routes the private MCP URL to the one create_quiz tool. The tool can only save drafts. All other pages go to Django.
- quizzes/schema.py validates 1–30 questions, four distinct options per question, and correct letters. A trainer must check factual accuracy.
- quizzes/models.py stores quizzes and scored attempts. quizzes/views.py checks ownership, locks publication, and grades answers. Refreshing the receipt does not create another attempt.
- templates/ contains sign-in and the four screens. base.html holds shared styling and the copy button.

Designed for low-stakes practice. A name is self-reported and a fresh form permits another attempt. Use fictional names for demos. Keep real student data out of shared test accounts. Before wider rollout, add abuse limits at the host and agree a retention policy with trainers.
