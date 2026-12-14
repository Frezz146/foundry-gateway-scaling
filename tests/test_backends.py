from loadgen.backends import parse_metric


def metric(dimensions, totals):
    return {
        "value": [
            {
                "timeseries": [
                    {
                        "metadatavalues": [{"name": {"value": k}, "value": v} for k, v in dimensions.items()],
                        "data": [{"total": total} for total in totals],
                    }
                ]
            }
        ]
    }


def test_request_series_become_rows_with_anonymous_account_labels():
    data = metric({"modeldeploymentname": "load-s4", "statuscode": "429"}, [3.0, None, 2.0])
    assert parse_metric(data, "y", "AzureOpenAIRequests") == [
        {"account": "y", "deployment": "load-s4", "status": "429", "requests": 5, "input_tokens": 0}
    ]


def test_token_series_fill_the_token_column():
    data = metric({"modeldeploymentname": "load-s1"}, [1000.0])
    assert parse_metric(data, "x", "InputTokens") == [
        {"account": "x", "deployment": "load-s1", "status": "", "requests": 0, "input_tokens": 1000}
    ]
