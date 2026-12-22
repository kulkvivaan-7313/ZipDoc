import unittest
from unittest.mock import Mock, patch

from ai_engine import extract_request


class AiEngineTests(unittest.TestCase):
    def engine_response(self, result):
        response = Mock()
        response.status_code = 200
        response.headers = {}
        response.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": __import__("json").dumps(result),
                    }
                }
            ]
        }
        return response

    def test_missing_city_requires_a_city_question(self):
        result = {
            "specialty": "Cardiology",
            "city": None,
            "additional_context": None,
            "needs_clarification": False,
            "clarification_question": None,
        }

        with patch(
            "ai_engine.requests.post",
            return_value=self.engine_response(result),
        ):
            response = extract_request("I need a cardiologist")

        self.assertTrue(response["needs_clarification"])
        self.assertEqual(
            response["clarification_question"],
            "What city should I search in?",
        )

    def test_emergency_guidance_is_not_replaced_by_city_question(self):
        result = {
            "specialty": None,
            "city": None,
            "additional_context": "potential_emergency",
            "needs_clarification": True,
            "clarification_question": "Contact local emergency services now.",
        }

        with patch(
            "ai_engine.requests.post",
            return_value=self.engine_response(result),
        ):
            response = extract_request("I cannot breathe")

        self.assertEqual(
            response["clarification_question"],
            "Contact local emergency services now.",
        )


if __name__ == "__main__":
    unittest.main()
