"""Stream the stack's Lambda logs live from CloudWatch, so you can watch AWS do the work while you use Folio.

    .venv/bin/python -m scripts.live_logs --profile ucs531-demo
"""

import argparse
import re
import time

import boto3

LABELS = {
    "GetPresignedUrl": "λ documents",  # upload URLs and "is my paper ready?" checks
    "ProcessDocumentBatch": "λ process",
    "HandleTextractResult": "λ textract",
    "GenerateEmbeddings": "λ embed",
    "HandleQuery": "λ query",
    "GenerateAnswer": "λ answer",
}
REPORT = re.compile(
    r"REPORT RequestId: \S+\s+Duration: ([\d.]+) ms\s+Billed Duration: (\d+) ms\s+"
    r"Memory Size: (\d+) MB\s+Max Memory Used: (\d+) MB(?:\s+Init Duration: ([\d.]+) ms)?"
)


def describe(message):
    """Turn one raw Lambda log line into a short readable line, or None to skip it."""
    text = message.strip()
    if text.startswith("START RequestId:"):
        return "invoked"
    if text.startswith("INIT_START"):
        return "cold start: AWS is starting a fresh execution environment"
    if text.startswith("END RequestId:") or not text:
        return None
    match = REPORT.search(text)
    if match:
        duration, billed, size, used, init = match.groups()
        cold = f" · cold start {float(init):.0f} ms" if init else ""
        return f"finished in {float(duration):.0f} ms · billed {billed} ms · {used} of {size} MB{cold}"
    return text


def function_log_groups(cloudformation, stack):
    """Map each Lambda log group in the stack to a short label."""
    groups = {}
    for page in cloudformation.get_paginator("list_stack_resources").paginate(StackName=stack):
        for resource in page["StackResourceSummaries"]:
            if resource["ResourceType"] == "AWS::Lambda::Function":
                label = LABELS.get(resource["LogicalResourceId"], resource["LogicalResourceId"])
                groups[f"/aws/lambda/{resource['PhysicalResourceId']}"] = label
    return groups


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--profile")
    parser.add_argument("--region", default="us-east-1")
    parser.add_argument("--stack", default="rag-pdf")
    args = parser.parse_args()

    session = boto3.Session(profile_name=args.profile, region_name=args.region)
    account = session.client("sts").get_caller_identity()["Account"]
    groups = function_log_groups(session.client("cloudformation"), args.stack)
    arns = [f"arn:aws:logs:{args.region}:{account}:log-group:{name}" for name in groups]
    width = max(len(label) for label in groups.values())
    print(f"Live from CloudWatch Logs · stack {args.stack} · {args.region} · {len(groups)} Lambda functions")
    print("Use Folio now. Each line below is a real Lambda invocation on AWS. Ctrl+C to stop.\n", flush=True)
    logs = session.client("logs")
    try:
        while True:  # one Live Tail session lasts at most three hours; start another when it ends
            for event in logs.start_live_tail(logGroupIdentifiers=arns)["responseStream"]:
                for item in event.get("sessionUpdate", {}).get("sessionResults", []):
                    line = describe(item["message"])
                    if not line:
                        continue
                    name = "/aws/lambda/" + item["logGroupIdentifier"].split("/aws/lambda/")[-1]
                    stamp = time.strftime("%H:%M:%S", time.localtime(item["timestamp"] / 1000))
                    print(f"{stamp}  {groups.get(name, name):<{width}}  {line}", flush=True)
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
