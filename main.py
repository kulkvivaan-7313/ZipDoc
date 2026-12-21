
# main.py powers the engine of the entire interface!
import os
from dotenv import load_dotenv
from ai_engine import extract_request


load_dotenv()





providers = ["Dr Kulkarni", "Dr. Kharwadkar", "Dr. Valsangkar"]
specialties = ["Cardiology", "Dermatology", "Neurology"]
location = ["Nanded", "Aurangabad", "Pune"]
desire = input("Describe your medical needs: ")
conversation = desire

result = extract_request(conversation)

if result["additional_context"] in ("potential_emergency", "serious_condition"):
    if result["additional_context"] == "potential_emergency":
        fallback_message = (
            "This may be a potential emergency. Contact local emergency services now "
            "or go to the nearest emergency department."
        )
    else:
        fallback_message = (
            "This may be a serious condition. Seek prompt medical evaluation. "
            "If symptoms become severe or urgent, contact local emergency services."
        )

    print(
        "ZipDoc:",
        result["clarification_question"]
        or fallback_message
    )
    raise SystemExit

while result["needs_clarification"] or not result["specialty"] or not result["city"]:

    question = result["clarification_question"]

    if not question:
        print("I need a little more information to help.")
        break

    print("ZipDoc:", question)

    answer = input("You: ")
    conversation += "\nUser: " + answer

    result = extract_request(conversation)

specialty = result["specialty"]
city = result["city"]

if not specialty or not city:
    print("ZipDoc: I don't have enough information to search yet.")
else:
    specialty = specialty.lower()
    city = city.lower()

    matches = 0
    for i in range(len(providers)):
        if specialties[i].lower() == specialty and location[i].lower() == city:
            print(f"Recommended provider: {providers[i]} in {location[i]} for {specialties[i]}.")
            matches += 1

    if matches == 0:
        print("No matching providers found.")