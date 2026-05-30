import os
import boto3
import httpx
from contextlib import asynccontextmanager
from fastapi import FastAPI
from datetime import datetime, timedelta

SNS_TOPIC_ARN = os.environ.get("SNS_TOPIC_ARN", "")
AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")
DUMMY_JSON = "https://dummyjson.com"


async def fetch_carts():
    async with httpx.AsyncClient() as client:
        response = await client.get(f"{DUMMY_JSON}/carts?limit=20")
        return response.json().get("carts", [])


async def fetch_products():
    async with httpx.AsyncClient() as client:
        response = await client.get(f"{DUMMY_JSON}/products?limit=20")
        return response.json().get("products", [])


def format_message(summary: dict) -> str:
    return f"""
📊 WeeklyPulse — {summary['period']}
━━━━━━━━━━━━━━━━━━━━━━━━
Total Orders:       {summary['total_orders']}
Revenue:            ${summary['total_revenue_usd']:,.2f}
After Discounts:    ${summary['total_after_discounts_usd']:,.2f}
Items Sold:         {summary['total_items_sold']}
Failed Orders:      {summary['failed_orders']}

🏆 Top Product:     {summary['top_product']['name']}
   Category:        {summary['top_product']['category']}
   Rating:          {summary['top_product']['rating']} / 5

Generated at: {summary['generated_at']}
    """.strip()


async def run_weekly_job():
    print("Running weekly job...")

    # Fetch data
    carts = await fetch_carts()
    products = await fetch_products()

    # Aggregate
    total_orders = len(carts)
    total_revenue = sum(cart.get("total", 0) for cart in carts)
    total_discounted = sum(cart.get("discountedTotal", 0) for cart in carts)
    total_items_sold = sum(cart.get("totalQuantity", 0) for cart in carts)
    top_product = max(products, key=lambda p: p.get("rating", 0))
    failed_orders = [c for c in carts if c.get("total", 0) == 0]

    week_start = (datetime.now() - timedelta(days=7)).strftime("%B %d")
    week_end = datetime.now().strftime("%B %d, %Y")

    summary = {
        "period": f"{week_start} – {week_end}",
        "total_orders": total_orders,
        "total_revenue_usd": round(total_revenue, 2),
        "total_after_discounts_usd": round(total_discounted, 2),
        "total_items_sold": total_items_sold,
        "top_product": {
            "name": top_product.get("title"),
            "category": top_product.get("category"),
            "rating": top_product.get("rating"),
        },
        "failed_orders": len(failed_orders),
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }

    print("Summary ready. Publishing to SNS...")

    # Publish to SNS only if topic ARN is set (skips in local dev)
    if SNS_TOPIC_ARN:
        sns = boto3.client("sns", region_name=AWS_REGION)
        sns.publish(
            TopicArn=SNS_TOPIC_ARN,
            Subject="📊 Your Weekly Business Summary",
            Message=format_message(summary),
        )
        print("Published to SNS successfully.")
    else:
        print("SNS_TOPIC_ARN not set — skipping publish (local mode).")

    return summary


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Runs automatically when the container starts
    await run_weekly_job()
    yield  # app runs after this point


app = FastAPI(lifespan=lifespan)


@app.get("/weekly-summary")
async def weekly_summary():
    # Still available for manual testing
    return await run_weekly_job()