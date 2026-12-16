import os

import httpx

API_URL = os.getenv("DOCUMIND_API_URL", "http://127.0.0.1:8000")


class ApiError(Exception):
    """A problem to show the user, with the HTTP status when there was one."""

    def __init__(self, message, status=None):
        super().__init__(message)
        self.message = message
        self.status = status


def make_http():
    return httpx.Client(base_url=API_URL, timeout=120)


def explain(response):
    """Turn an error response into one readable sentence."""
    try:
        detail = response.json()["detail"]
    except (ValueError, KeyError, TypeError):
        return f"The server returned an error ({response.status_code})."
    if isinstance(detail, list):  # input validation problems
        parts = []
        for item in detail:
            field = ".".join(str(part) for part in item.get("loc", [])[1:])
            parts.append(f"{field}: {item.get('msg', 'invalid')}" if field else item.get("msg", "invalid"))
        return "; ".join(parts)
    return str(detail)


class DocuMindClient:
    """Everything the chat needs from the API, in one small class."""

    def __init__(self, http, token=None):
        self.http = http
        self.token = token

    def register(self, email, password):
        return self._sign_in("/auth/register", email, password)

    def login(self, email, password):
        return self._sign_in("/auth/login", email, password)

    def documents(self):
        return self._send("GET", "/documents").json()

    def upload(self, name, data):
        return self._send("POST", "/documents", files={"file": (name, data)}).json()

    def delete(self, document_id):
        self._send("DELETE", f"/documents/{document_id}")

    def ask(self, question, earlier_questions):
        body = {"question": question, "earlier_questions": earlier_questions}
        return self._send("POST", "/ask", json=body).json()

    def _sign_in(self, path, email, password):
        response = self._send("POST", path, json={"email": email, "password": password})
        self.token = response.json()["access_token"]
        return self.token

    def _send(self, method, path, **options):
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        try:
            response = self.http.request(method, path, headers=headers, **options)
        except httpx.TimeoutException:
            raise ApiError("The server took too long to answer.")
        except httpx.HTTPError:
            raise ApiError("Cannot reach the DocuMind API. Is it running?")
        if response.status_code >= 400:
            raise ApiError(explain(response), response.status_code)
        return response
