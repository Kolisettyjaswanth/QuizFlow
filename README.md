# QuizFlow · Instant assessments for trainers

A trainer asks Claude to write a quiz, checks the draft, then shares one link with the class. Students enter their name and submit answers without signing up. Django calculates each score on the server. Claude can close after creating the draft. The app makes no AI calls and needs no AI keys.

## Deploy for the Volopay demo

1. Sign in to [Render](https://dashboard.render.com/) with GitHub. Create a Blueprint from Kolisettyjaswanth/QuizFlow on main. The render.yaml file defines a Python web service and PostgreSQL database. Review both plans and costs before confirming. Pick a database that will remain active through evaluation.
2. Set TRAINER_PASSWORD to a new random password of at least 16 characters. Save it privately. The username is trainer. Use this deployment only for demo data. Wait for the service to go live.
3. Open its HTTPS address and sign in. Expand **Create a quiz with Claude** and click **Copy MCP URL**. This private link grants draft creation. Keep it out of public videos, GitHub, and logs. Only send the demo link and demo credentials privately to evaluators.
4. In Claude, open connector settings, add a custom connector named QuizFlow, paste the complete URL, and connect. Enable QuizFlow in the chat. No OAuth client details are needed. A local address will not work with cloud Claude.
5. Ask Claude to “Use QuizFlow to create a three-question beginner quiz about Python loops. Provide four distinct choices per question and the correct letter A, B, C or D.” Approve create_quiz. Refresh the dashboard to see the draft.
6. Change a question, check the selected answers, save, reopen and publish. Publishing locks the draft so everyone's score uses the same questions. Copy the student link, open in a private browser window, and submit under a fictional name. Refresh Results and verify the score. Repeat once on a phone before recording.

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

See [the five-minute demo guide](DEMO.md).
