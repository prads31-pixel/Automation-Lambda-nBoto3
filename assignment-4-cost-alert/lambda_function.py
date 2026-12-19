import os
import boto3
from datetime import datetime, timedelta, timezone

ce = boto3.client("ce", region_name="us-east-1")
sns = boto3.client("sns")

def lambda_handler(event, context):
    topic_arn = os.environ["SNS_TOPIC_ARN"]
    threshold = float(os.environ.get("COST_THRESHOLD_USD", "5.00"))

    today = datetime.now(timezone.utc).date()
    start_of_month = today.replace(day=1)

    # Cost Explorer end date is exclusive; if today is the 1st of the month, query yesterday to today
    if today == start_of_month:
        query_start = (today - timedelta(days=1)).strftime("%Y-%m-%d")
    else:
        query_start = start_of_month.strftime("%Y-%m-%d")
    query_end = today.strftime("%Y-%m-%d")

    response = ce.get_cost_and_usage(
        TimePeriod={"Start": query_start, "End": query_end},
        Granularity="MONTHLY",
        Metrics=["UnblendedCost"],
        GroupBy=[{"Type": "DIMENSION", "Key": "SERVICE"}]
    )

    total_cost = 0.0
    service_lines = []

    for result in response.get("ResultsByTime", []):
        for group in result.get("Groups", []):
            service_name = group["Keys"][0]
            amount = float(group["Metrics"]["UnblendedCost"]["Amount"])
            total_cost += amount
            if amount > 0:
                service_lines.append(f"  - {service_name}: ${amount:.4f}")

    # Fallback if no service groups had spend > 0
    if not service_lines:
        service_lines.append("  - No billable service usage recorded yet ($0.00)")

    breakdown_text = "\n".join(sorted(service_lines))
    print(f"Billing Period: {query_start} to {query_end} | Total MTD Cost: ${total_cost:.4f} | Threshold: ${threshold:.2f}")

    alert_triggered = total_cost >= threshold

    if alert_triggered:
        subject = f"[AWS Cost Alert] MTD Spend ${total_cost:.2f} exceeded ${threshold:.2f} threshold"
        message = (
            f"AWS Daily Cost Monitoring Report\n"
            f"=================================\n"
            f"Period Covered : {query_start} to {query_end} (UTC)\n"
            f"Total MTD Spend: ${total_cost:.4f} USD\n"
            f"Alert Threshold: ${threshold:.2f} USD\n\n"
            f"Service-Level Breakdown:\n"
            f"{breakdown_text}\n\n"
            f"Action: Review active resources in the AWS Billing & Cost Management console."
        )

        sns.publish(
            TopicArn=topic_arn,
            Subject=subject[:100],
            Message=message
        )
        print("SUCCESS: Cost alert email published to SNS.")
    else:
        print("INFO: Spend is below threshold. No SNS notification sent.")

    return {
        "period": f"{query_start} to {query_end}",
        "total_mtd_cost_usd": round(total_cost, 4),
        "threshold_usd": threshold,
        "alert_triggered": alert_triggered
    }
