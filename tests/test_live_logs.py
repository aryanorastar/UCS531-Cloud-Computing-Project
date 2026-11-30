from scripts.live_logs import describe, function_log_groups


def test_describe_summarises_lambda_lifecycle_lines():
    assert describe("START RequestId: 1f2e Version: $LATEST\n") == "invoked"
    assert describe("END RequestId: 1f2e\n") is None
    warm = "REPORT RequestId: 1f2e\tDuration: 812.34 ms\tBilled Duration: 813 ms\tMemory Size: 1024 MB\tMax Memory Used: 98 MB\t\n"
    assert describe(warm) == "finished in 812 ms · billed 813 ms · 98 of 1024 MB"
    cold = warm.rstrip() + "\tInit Duration: 401.7 ms\n"
    assert describe(cold) == "finished in 812 ms · billed 813 ms · 98 of 1024 MB · cold start 402 ms"
    assert describe("INIT_START Runtime Version: python:3.12.v86\n").startswith("cold start")
    assert describe("[ERROR] Something failed\n") == "[ERROR] Something failed"


class FakeCloudFormation:
    def get_paginator(self, name):
        assert name == "list_stack_resources"
        return self

    def paginate(self, StackName):
        assert StackName == "rag-pdf"
        yield {
            "StackResourceSummaries": [
                {
                    "ResourceType": "AWS::Lambda::Function",
                    "LogicalResourceId": "HandleQuery",
                    "PhysicalResourceId": "rag-pdf-HandleQuery-abc",
                },
                {
                    "ResourceType": "AWS::S3::Bucket",
                    "LogicalResourceId": "DocumentsBucket",
                    "PhysicalResourceId": "bucket",
                },
                {
                    "ResourceType": "AWS::Lambda::Function",
                    "LogicalResourceId": "Other",
                    "PhysicalResourceId": "rag-pdf-Other-x",
                },
            ]
        }


def test_function_log_groups_labels_only_lambdas():
    assert function_log_groups(FakeCloudFormation(), "rag-pdf") == {
        "/aws/lambda/rag-pdf-HandleQuery-abc": "λ query",
        "/aws/lambda/rag-pdf-Other-x": "Other",
    }
