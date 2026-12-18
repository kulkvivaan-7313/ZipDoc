# main.py powers the engine of the entire interface!
import os
from dotenv import load_dotenv
from huggingface_hub import InferenceClient

load_dotenv()

token = os.getenv("HF_TOKEN")

if not token:
    print("API token not found!")
else:
    print("API token loaded successfully!")






providers = ["Dr Kulkarni", "Dr. Kharwadkar", "Dr. Valsangkar"]
specialties = ["Cardiology", "Dermatology", "Neurology"]
location = ["Nanded", "Aurangabad", "Pune"]
desire = input("Describe your medical needs (include specialty and city): ")

desire = desire.lower()

matches = 0
for i in range(len(providers)):
    if specialties[i] in desire and location[i] in desire:
        print(f"Recommended provider: {providers[i]} in {location[i]} for {specialties[i]}.")
        matches += 1
    else:
        print(f"No match found for {specialties[i]} in {location[i]}.")