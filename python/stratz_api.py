from collections import deque
from email.utils import parsedate_to_datetime
import http.client
import json
import logging
import time


LIMITS = ((1, 20), (60, 250), (3600, 2000), (86400, 10000))
LOGGER = logging.getLogger(__name__)

RANK_QUERY = """
query Europe($skip: Long!, $take: Long!) {
  leaderboard { season(request: {leaderBoardDivision: EUROPE}) {
    playerCount players(skip: $skip, take: $take) { rank steamAccountId divisionId }
  } }
}
"""

MATCH_QUERY = """
query Ranked($account: Long!, $take: Int!, $order: FindMatchPlayerOrderBy!, $after: Long) {
  player(steamAccountId: $account) {
    steamAccountId steamAccount { name }
    matches(request: {take: $take, lobbyTypeIds: [7], after: $after, orderBy: $order}) {
      id startDateTime didRadiantWin gameMode lobbyType gameVersionId
      players(steamAccountId: $account) {
        steamAccountId position heroId kills deaths assists goldPerMinute experiencePerMinute
        isRadiant isVictory imp
      }
    }
  }
}
"""

DICTIONARY_QUERY = """
query Dictionaries {
  constants { heroes { id name displayName } gameVersions { id name asOfDateTime } }
}
"""


def limiter():
    return [(seconds, quota, deque()) for seconds, quota in LIMITS]


def reserve_request(windows):
    while True:
        now = time.monotonic()
        wait = 0
        for seconds, quota, history in windows:
            while history and now - history[0] >= seconds:
                history.popleft()
            if len(history) >= quota:
                wait = max(wait, history[0] + seconds - now)
        if wait <= 0:
            for _, _, history in windows:
                history.append(now)
            return
        LOGGER.warning("Достигнута квота STRATZ, ожидание %.1f с", wait)
        time.sleep(wait)


def retry_delay(header, fallback):
    if header:
        try:
            return max(0, int(header))
        except ValueError:
            try:
                return max(0, parsedate_to_datetime(header).timestamp() - time.time())
            except (ValueError, TypeError, OverflowError):
                pass
    return fallback


def request(token, windows, query, variables=None):
    for attempt in range(3):
        reserve_request(windows)
        client = http.client.HTTPSConnection("api.stratz.com", timeout=30)
        try:
            client.request("POST", "/graphql", json.dumps({"query": query, "variables": variables or {}}), {
                "Authorization": f"Bearer {token}", "User-Agent": "STRATZ_API",
                "Content-Type": "application/json",
            })
            response = client.getresponse()
            status = response.status
            if status == 200:
                try:
                    payload = json.load(response)
                except (ValueError, UnicodeError):
                    raise RuntimeError("Некорректный JSON STRATZ") from None
                if not isinstance(payload, dict) or payload.get("errors") or not isinstance(payload.get("data"), dict):
                    raise RuntimeError("STRATZ вернул ошибку GraphQL или некорректные данные")
                return payload["data"]
            reason = f"STRATZ HTTP {status}"
            delay = retry_delay(response.getheader("Retry-After"), 2**attempt)
            if status != 429 and not 500 <= status < 600:
                raise RuntimeError(reason)
        except (OSError, http.client.HTTPException):
            reason = "Сетевая ошибка STRATZ или тайм-аут"
            delay = 2**attempt
        finally:
            client.close()
        LOGGER.warning("%s, попытка %d из 3", reason, attempt + 1)
        if attempt < 2:
            time.sleep(delay)
    raise RuntimeError(reason)


def rank_page(api, skip, take):
    return api(RANK_QUERY, {"skip": skip, "take": take})["leaderboard"]["season"]


def ranked_matches(api, account, take, after=None):
    return api(MATCH_QUERY, {
        "account": account, "take": take, "order": "ASC" if after is not None else "DESC", "after": after,
    })["player"]
