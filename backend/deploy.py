"""
FeedCheck Deployment Script - Deploy pipeline to RocketRide Cloud.

Run this script to deploy the FeedCheck verification pipeline to
RocketRide Cloud (cloud.rocketride.ai) for production use.
"""

import os
import json
import asyncio
from dotenv import load_dotenv
from rocketride import RocketRideClient

load_dotenv()


async def deploy():
    """Deploy the FeedCheck pipeline to RocketRide Cloud."""
    uri = os.getenv("ROCKETRIDE_URI", "https://cloud.rocketride.ai")
    api_key = os.getenv("ROCKETRIDE_APIKEY", "")

    if not api_key:
        print("ERROR: ROCKETRIDE_APIKEY not set in .env")
        return

    print(f"Connecting to RocketRide Cloud at {uri}...")

    async with RocketRideClient(uri=uri, auth=api_key) as client:
        # Load pipeline definition
        with open("pipeline.pipe", "r") as f:
            pipeline_config = json.load(f)

        print(f"Pipeline: {pipeline_config['name']}")
        print(f"Project ID: {pipeline_config['project_id']}")

        # Validate pipeline before deploying
        print("Validating pipeline...")
        validation = await client.validate(pipeline_config)
        print(f"Validation result: {validation}")

        # Deploy to cloud (manual trigger - called on demand by API)
        print("Deploying pipeline to RocketRide Cloud...")
        record = await client.deploy.add(pipeline_config, schedule="manual")
        print(f"Deployment successful!")
        print(f"  State: {record.get('state')}")
        print(f"  Schedule: {record.get('schedule')}")
        print(f"  Project ID: {pipeline_config['project_id']}")

        # Verify deployment
        status = await client.deploy.status(pipeline_config["project_id"])
        print(f"\nDeployment status: {status.get('state')}")

        # List all deployments
        deployments = await client.deploy.list()
        print(f"\nTotal deployments: {len(deployments)}")
        for dep in deployments:
            print(
                f"  - {dep['pipeline']['project_id']}: {dep['state']} ({dep['schedule']})"
            )

    print("\nDone! Pipeline is live on RocketRide Cloud.")
    print("The FastAPI backend will use this pipeline for claim verification.")


if __name__ == "__main__":
    asyncio.run(deploy())
