
import requests
import json
import re
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

url = "https://www.grexlabs.in/api/v1/chat/completions"

def extract_request(user_prompt):

    response = None

    for attempt in range(3):
        try:
            response = requests.post(
                url,
                json={
                    "model": "auto:free",
                    "response_format": {"type": "json_object"},
                    "temperature": 0.2,
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "You are ZipDoc, a healthcare provider-search assistant. "
                                "Extract the medical specialty and city from the user's conversation. "
                                "Return only valid JSON with exactly five keys: specialty, city, additional_context, needs_clarification, and clarification_question. "
                                "The needs_clarification value must be a JSON Boolean: true or false, never a quoted string. "
                                "Use actual JSON null values when information is missing, never the string 'null'. "
                                "Do not invent provider information. "
                                "Return the medical specialty as a standard specialty name, not as the name of a doctor. "
                                "For example, use Cardiology, not Cardiologist. "
                                "Interpret common slang, abbreviations, misspellings, and conversational language using context. "
                                "Never infer a medical specialty from vague symptoms alone. "
                                "Extract useful context without diagnosing the user. "
                                "Ask a follow-up question only when the specialty or city is missing or genuinely unclear. "
                                "Do not ask about tumor size, benign or malignant status, or other diagnostic details. "
                                "Ask exactly one short question at a time. "
                                "Do not ask about personal stories, emotional circumstances, or unnecessary symptom details. "
                                "If the specialty and city are already known, do not ask additional questions. "
                                "Preserve previously extracted information throughout the conversation. "
                                "Never discard a previously identified specialty or city unless the user explicitly corrects it. "
                                "Always return only the city name in the city field. "
                                "Remove state names, country names, postal codes, and unnecessary location details. "
                                "For example, return Nanded for 'Nanded, Maharashtra, India'. "
                                "Never guess a city if it is unclear. "
                                "You are not a therapist and must not conduct lengthy medical interviews. "
                                "If a potential emergency is described, do not continue routine provider-search questioning. "
                                "For a potential emergency, set additional_context to the exact string 'potential_emergency' "
                                "Since not all countries use 911, provide the response 'Contact local emergency services now or go to the nearest emergency department.' "
                                "and put immediate safety escalation guidance in clarification_question. "
                                "If a serious condition is described, set additional_context to the exact string 'serious_condition' "
                                "and put prompt medical-evaluation guidance in clarification_question. "
                                "Do not diagnose or declare a situation safe. "
                                "Return raw JSON only. Never use Markdown code fences, explanations, introductions, or alternative responses."
                            )
                        },
                        {
                            "role": "user",
                            "content": user_prompt
                        }
                    ]
                },
                timeout=60
            )

            if response.status_code == 429 or response.status_code >= 500:
                if attempt == 2:
                    raise ConnectionError(
                        "ZipDoc could not connect to the AI service. Please try again later."
                    )

                retry_after = response.headers.get("Retry-After")
                delay = 2 ** attempt

                if retry_after:
                    retry_after = retry_after.strip()
                    if retry_after.isdigit():
                        delay = int(retry_after)
                    else:
                        try:
                            retry_at = parsedate_to_datetime(retry_after)
                            delay = max(
                                0,
                                (retry_at - datetime.now(timezone.utc)).total_seconds()
                            )
                        except (TypeError, ValueError):
                            pass

                print("Temporary service error:", response.status_code)
                time.sleep(delay)
                continue

            break

        except requests.exceptions.RequestException as error:
            print("Connection error:", error)

            if attempt == 2:
                raise ConnectionError(
                    "ZipDoc could not connect to the AI service. Please try again later."
                ) from error

            time.sleep(2)

    print("Status:", response.status_code)
    response.raise_for_status()

    try:
        data = response.json()
        ai_response = data["choices"][0]["message"]["content"]
    except (json.JSONDecodeError, KeyError, IndexError, TypeError) as error:
        raise ValueError(
            "The AI service returned an invalid response. Please try again."
        ) from error

    if not isinstance(ai_response, str):
        raise ValueError(
            "The AI service returned an invalid response. Please try again."
        )

    print("RAW AI RESPONSE:", repr(ai_response))

    fenced_json = re.search(
        r"```(?:json)?\s*(\{.*\})\s*```",
        ai_response,
        re.DOTALL | re.IGNORECASE
    )
    json_text = fenced_json.group(1) if fenced_json else ai_response

    try:
        result = json.loads(json_text)
    except json.JSONDecodeError:
        result = None

        for index, character in enumerate(ai_response):
            if character != "{":
                continue

            try:
                result, _ = json.JSONDecoder().raw_decode(ai_response, index)
                break
            except json.JSONDecodeError:
                continue

        if result is None:
            raise ValueError(
                "The AI returned an invalid JSON response. Please try again."
            )

    required_keys = [
        "specialty",
        "city",
        "additional_context",
        "needs_clarification",
        "clarification_question"
    ]

    if not isinstance(result, dict):
        raise ValueError("The AI response must be a JSON object.")

    if set(result.keys()) != set(required_keys):
        raise ValueError("The AI response must contain exactly the required fields.")

    if isinstance(result["needs_clarification"], str):
        normalized_boolean = result["needs_clarification"].strip().lower()
        if normalized_boolean in ("true", "false"):
            result["needs_clarification"] = normalized_boolean == "true"

    if not isinstance(result["needs_clarification"], bool):
        raise ValueError("Invalid needs_clarification value.")

    for key in ["specialty", "city", "additional_context", "clarification_question"]:
        if result[key] is not None and not isinstance(result[key], str):
            raise ValueError(f"Invalid data type for {key}.")

        if result[key] == "null":
            result[key] = None

    if isinstance(result["city"], str) and not result["city"].strip():
        result["city"] = None

    if (
        result["city"] is None
        and result["additional_context"] not in (
            "potential_emergency",
            "serious_condition",
        )
    ):
        result["needs_clarification"] = True
        result["clarification_question"] = "What city should I search in?"

    return result
