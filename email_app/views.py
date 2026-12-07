import json
import logging
from authlib.integrations.django_client import OAuth
from django.conf import settings
from django.db import DatabaseError
from django.http import JsonResponse, StreamingHttpResponse
from django.shortcuts import redirect, render, redirect
from django.urls import reverse
from django.views.decorators.http import require_POST
from urllib.parse import quote_plus, urlencode
from .forms import RephraseForm
from .utils.gemini import RephraseError, rephrase_text, stream_rephrase
from .utils.fact_check import missing_facts
from .utils.rate_limit import consume_rewrite
from .models import RephrasedText

oauth = OAuth()
logger = logging.getLogger(__name__)


def _session_user_id(session_user):
    if not isinstance(session_user, dict):
        return None
    userinfo = session_user.get("userinfo")
    if not isinstance(userinfo, dict):
        return None
    user_id = userinfo.get("sub")
    return user_id if isinstance(user_id, str) and user_id else None


def _save_rewrite(session_user, text, rewritten, changed_facts):
    if not changed_facts:
        email = session_user.get("userinfo", {}).get("email")
        if email:
            RephrasedText.objects.create(
                user_email=email, original_text=text, rephrased_text=rewritten
            )


oauth.register(
    "auth0",
    client_id=settings.AUTH0_CLIENT_ID,
    client_secret=settings.AUTH0_CLIENT_SECRET,
    client_kwargs={
        "scope": "openid profile email",
    },
    server_metadata_url=f"https://{settings.AUTH0_DOMAIN}/.well-known/openid-configuration",
)


def index(request):
    # Initialize rephrased text to an empty string
    rephrased_text = ''
    changed_facts = []

    # Fetch user session data for displaying in the template
    session_user = request.session.get('user')
    session_pretty = json.dumps(session_user, indent=4) if session_user else ''
    
    # Handle the form submission for rephrasing text
    if request.method == 'POST':
        form = RephraseForm(request.POST)
        if form.is_valid():
            text = form.cleaned_data['text_to_rephrase']
            try:
                user_id = _session_user_id(session_user)
                if not user_id:
                    form.add_error(None, "Please log in to rephrase an email.")
                    return render(request, "index.html", {"session": session_user, "form": form})
                if not consume_rewrite(user_id):
                    form.add_error(None, "You have reached the limit of 100 rewrites per UTC day.")
                    return render(request, "index.html", {"session": session_user, "form": form})
                rephrased_text = rephrase_text(text, form.cleaned_data["tone"])
                changed_facts = missing_facts(text, rephrased_text, form.cleaned_data["protected_names"])
                _save_rewrite(session_user, text, rephrased_text, changed_facts)
            except RephraseError:
                logger.exception("Email rephrasing failed")
                form.add_error(None, "Could not rephrase your email. Please try again later.")
            except DatabaseError:
                logger.exception("Could not check the rewrite limit or save the email")
                rephrased_text = ""
                changed_facts = []
                form.add_error(None, "Could not check the rewrite limit or save the email. Please try again later.")

    else:
        form = RephraseForm()

   

    #if session_user:
    #    

    # Render the response with both session data and rephrased text
    return render(
        request,
        "index.html",
        context={
            "session": session_user,
            "pretty": session_pretty,
            "form": form,
            "rephrased_text": rephrased_text,
            "changed_facts": changed_facts,
        }
    )


@require_POST
def rewrite_stream(request):
    session_user = request.session.get("user")
    user_id = _session_user_id(session_user)
    if not user_id:
        return JsonResponse({"error": "Please log in to rephrase an email."}, status=401)

    form = RephraseForm(request.POST)
    if not form.is_valid():
        return JsonResponse({"error": "Please check your input.", "errors": form.errors}, status=400)
    try:
        if not consume_rewrite(user_id):
            return JsonResponse({"error": "You have reached the limit of 100 rewrites per UTC day."}, status=429)
    except DatabaseError:
        logger.exception("Could not check the rewrite rate limit")
        return JsonResponse({"error": "Could not check the rewrite limit. Please try again later."}, status=503)

    text = form.cleaned_data["text_to_rephrase"]
    names = form.cleaned_data["protected_names"]
    tone = form.cleaned_data["tone"]

    def generate():
        yield json.dumps({"type": "status", "message": "Generating an unverified preview..."}) + "\n"
        try:
            for event in stream_rephrase(text, tone):
                if event["type"] == "complete":
                    changed_facts = missing_facts(text, event["text"], names)
                    _save_rewrite(session_user, text, event["text"], changed_facts)
                    event["changed_facts"] = changed_facts
                yield json.dumps(event) + "\n"
        except (RephraseError, DatabaseError):
            logger.exception("Email rephrasing failed")
            yield json.dumps({"type": "error", "message": "Could not complete the rewrite. It was not saved."}) + "\n"

    response = StreamingHttpResponse(generate(), content_type="application/x-ndjson")
    response["Cache-Control"] = "no-store"
    response["X-Accel-Buffering"] = "no"
    return response


def callback(request):
    token = oauth.auth0.authorize_access_token(request)
    request.session["user"] = token
    return redirect(request.build_absolute_uri(reverse("index")))


def login(request):
    return oauth.auth0.authorize_redirect(
        request, request.build_absolute_uri(reverse("callback"))
    )


def logout(request):
    request.session.clear()

    return redirect(
        f"https://{settings.AUTH0_DOMAIN}/v2/logout?"
        + urlencode(
            {
                "returnTo": request.build_absolute_uri(reverse("index")),
                "client_id": settings.AUTH0_CLIENT_ID,
            },
            quote_via=quote_plus,
        ),
    )


def history(request):


    session_user = request.session.get('user')
    session_pretty = json.dumps(session_user, indent=4) if session_user else ''

    email = None
    user_history = []
    if session_user:
        email = session_user.get('userinfo', {}).get('email')
        if email:
            # Retrieve history data for the current user
            user_history = RephrasedText.objects.filter(user_email=email).order_by('-created_at')



    return render(
        request, 
        'history.html', 
        context={
        'session': session_user,
        'pretty': session_pretty,
        'user_history': user_history,
        }
    )