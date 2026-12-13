import uuid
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
                prompt=data.get(f"prompt{i}", ""),
                options=[data.get(f"{letter}{i}", "") for letter in "ABCD"],
                correct=data.get(f"correct{i}", ""),
            )
            for i in range(1, len(quiz.questions) + 1)
        ]
        try:
            draft = Draft(title=quiz.title, questions=quiz.questions)
        except ValidationError:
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
    return render(
        request,
        "results.html",
        {
            "quiz": quiz,
            "link": request.build_absolute_uri(reverse("exam", args=[quiz.code])),
            "attempts": quiz.attempts.order_by("-submitted"),
        },
    )


@never_cache
def exam(request, code, receipt=None):
    quiz = get_object_or_404(Quiz, code=code, published=True)
    if receipt:
        return render(
            request,
            "exam.html",
            {
                "quiz": quiz,
                "attempt": get_object_or_404(Attempt, quiz=quiz, receipt=receipt),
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
            Attempt.objects.get_or_create(
                quiz=quiz, receipt=key, defaults={"name": name, "score": score}
            )
            return redirect("receipt", code, key)
    for i, question in enumerate(quiz.questions, 1):
        question.pop("correct", None)
        question["selected"] = request.POST.get(str(i))
    return render(request, "exam.html", {"quiz": quiz, "ticket": ticket})
