import csv
import uuid

from django.http import HttpResponse
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.http import require_GET
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.core import signing
from django.views.decorators.cache import never_cache
from pydantic import ValidationError
from .models import Quiz, Attempt
from .schema import Draft
from .insights import class_report, feedback, percentage
from .connector import connector_path


@login_required
@never_cache
def home(request):
    quizzes = (
        Quiz.objects.filter(owner=request.user)
        .annotate(total=Count("attempts"))
        .order_by("-id")
    )
    return render(
        request,
        "home.html",
        {
            "quizzes": quizzes,
            "connector": request.build_absolute_uri(connector_path(request.user)),
        },
    )


@login_required
@never_cache
def edit(request, pk):
    quiz = get_object_or_404(Quiz, pk=pk, owner=request.user)
    if quiz.published:
        return redirect("results", pk)
    if request.method == "POST":
        data = request.POST
        if data.get("revision") != str(quiz.revision):
            messages.error(request, "This draft has changed. Reopen it before editing.")
            return redirect("home")
        quiz.title = data.get("title", "")
        quiz.questions = [
            dict(
                topic=data.get(f"topic{i}", quiz.questions[i - 1].get("topic", "")),
                prompt=data.get(f"prompt{i}", ""),
                options=[data.get(f"{letter}{i}", "") for letter in "ABCD"],
                correct=data.get(f"correct{i}", ""),
            )
            for i in range(1, len(quiz.questions) + 1)
        ]
        try:
            draft = Draft(title=quiz.title, questions=quiz.questions)
        except ValidationError as exc:
            if any("topic" in error["loc"] for error in exc.errors()):
                messages.error(request, "Use a topic of up to 60 characters without null characters.")
                return render(request, "edit.html", {"quiz": quiz})
            messages.error(
                request,
                "Check the title, question text and correct answers. Use four different options per question.",
            )
        else:
            live = data.get("action") == "publish"
            if not Quiz.objects.filter(
                pk=pk, owner=request.user, revision=quiz.revision, published=False
            ).update(**draft.model_dump(), published=live, revision=quiz.revision + 1):
                messages.error(
                    request,
                    "This draft has changed. Open the latest version before editing.",
                )
                return redirect("home")
            messages.success(
                request,
                "Published. Your student link is ready." if live else "Draft saved.",
            )
            return redirect("results" if live else "edit", pk)
    return render(request, "edit.html", {"quiz": quiz})


@login_required
@never_cache
def results(request, pk):
    quiz = get_object_or_404(Quiz, pk=pk, owner=request.user, published=True)
    attempts = list(quiz.attempts.order_by("-submitted", "-pk"))
    return render(
        request,
        "results.html",
        {
            "quiz": quiz,
            "link": request.build_absolute_uri(reverse("exam", args=[quiz.code])),
            "attempts": attempts,
            "report": class_report(quiz.questions, attempts),
        },
    )


def spreadsheet_text(value):
    # Excel may interpret a quoted field as a formula, even after leading spaces.
    first = next((c for c in value if not c.isspace() and c != "\ufeff"), None)
    if first in ("=", "+", "-", "@", "＝", "＋", "－", "＠") or value.startswith(("\t", "\r", "\n")):
        return "'" + value
    return value


@login_required
@never_cache
@require_GET
def export_results(request, pk):
    quiz = get_object_or_404(Quiz, pk=pk, owner=request.user, published=True)
    total = len(quiz.questions)
    filename = slugify(quiz.title)[:60] or "assessment"
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}-{pk}-results.csv"'
    response.write("\ufeff")
    writer = csv.writer(response, quoting=csv.QUOTE_ALL)
    writer.writerow(["Assessment title", "Student name", "Score", "Total marks",
                     "Percentage", "Correct answers", "Incorrect answers",
                     "Submission date", "Submission time", "Timezone"])
    for attempt in quiz.attempts.defer("answers").order_by("-submitted", "-pk").iterator():
        local = timezone.localtime(attempt.submitted)
        writer.writerow([spreadsheet_text(quiz.title), spreadsheet_text(attempt.name),
                         attempt.score, total, percentage(attempt.score, total),
                         attempt.score, total - attempt.score, local.date().isoformat(),
                         local.strftime("%H:%M:%S"), "IST (UTC+05:30)"])
    return response


@never_cache
def exam(request, code, receipt=None):
    quiz = get_object_or_404(Quiz, code=code, published=True)
    if receipt:
        attempt = get_object_or_404(Attempt, quiz=quiz, receipt=receipt)
        return render(
            request,
            "exam.html",
            {
                "quiz": {"title": quiz.title},
                "total": len(quiz.questions),
                "attempt": {"name": attempt.name, "score": attempt.score},
                **feedback(quiz.questions, attempt),
            },
        )
    ticket = signing.dumps([str(code), str(uuid.uuid4())])
    if request.method == "POST":
        data = request.POST
        name = data.get("name", "").strip()
        answers = [data.get(str(i)) for i in range(1, len(quiz.questions) + 1)]
        try:
            original, key = signing.loads(data.get("ticket", ""), max_age=86400)
        except (signing.BadSignature, ValueError):
            original = None
        if (
            original != str(code)
            or not answers
            or "\x00" in name
            or not 1 <= len(name) <= 80
            or any(a not in list("ABCD") for a in answers)
        ):
            messages.error(
                request,
                "Enter your name and answer every question. Refresh if the form expired.",
            )
        else:
            score = sum(a == q["correct"] for a, q in zip(answers, quiz.questions))
            # One atomic insert under the unique receipt constraint. Retries never
            # update the original answers, name or score.
            Attempt.objects.get_or_create(
                quiz=quiz, receipt=key, defaults={"name": name, "score": score, "answers": answers}
            )
            return redirect("receipt", code, key)
    for i, question in enumerate(quiz.questions, 1):
        question.pop("correct", None)
        question["selected"] = request.POST.get(str(i))
    return render(request, "exam.html", {"quiz": quiz, "ticket": ticket})
