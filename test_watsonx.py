import os
from dotenv import load_dotenv
from ibm_watsonx_ai import Credentials, APIClient

load_dotenv()

credentials = Credentials(
    url=os.getenv("WATSONX_URL"),
    api_key=os.getenv("IBM_API_KEY")
)

client = APIClient(credentials)

print("\n--- PROJECTS AVAILABLE IN THIS ACCOUNT ---")

try:
    projects = client.projects.list()

    print(projects.to_string(index=False))

except Exception as e:
    print("PROJECT LIST ERROR:", e)

print("\n--- CHECKING YOUR CONFIGURED PROJECT ---")

try:
    details = client.projects.get_details(
        project_id=os.getenv("WATSONX_PROJECT_ID")
    )

    print("PROJECT FOUND!")
    print(details)

except Exception as e:
    print("PROJECT NOT FOUND:")
    print(e)