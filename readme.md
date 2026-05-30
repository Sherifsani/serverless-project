# 📊 WeeklyPulse

A serverless notification system that automatically delivers a weekly business summary to your team every Saturday — built on AWS using EventBridge, ECS Fargate, and SNS.

Built as a training project for the **AWS Cloud Club** to demonstrate event-driven, serverless architecture on AWS.

---

## How it works

Every Saturday at 2:10pm (WAT), EventBridge triggers an ECS Fargate task. The container starts up, fetches mock business data from [DummyJSON](https://dummyjson.com), formats a summary, and publishes it to an SNS topic. SNS fans it out to all subscribers — email, SMS, Slack, or whatever you configure.

```
EventBridge (cron)
      │
      ▼
ECS Fargate Task
      │
      ├──► DummyJSON API (fetch carts + products)
      │
      ▼
  SNS Topic
      │
      ├──► Email
      ├──► SMS
      └──► Slack webhook
```

The summary looks like this:

```
📊 WeeklyPulse — May 23 – May 30, 2026
━━━━━━━━━━━━━━━━━━━━━━━━
Total Orders:       20
Revenue:            $2,453.70
After Discounts:    $2,134.20
Items Sold:         87
Failed Orders:      0

🏆 Top Product:     iPhone 9
   Category:        smartphones
   Rating:          4.69 / 5

Generated at: 2026-05-30 14:10:00
```

---

## Project structure

```
weeklypulse/
├── main.py            # FastAPI app — fetches data, formats summary, publishes to SNS
├── Dockerfile         # Container definition
├── requirements.txt   # Python dependencies
└── README.md
```

---

## AWS services used

| Service | Role |
|---|---|
| **EventBridge Scheduler** | Triggers the ECS task every Saturday at 2:10pm WAT |
| **EC2** | Used to clone the repo, configure AWS CLI, build and push the Docker image to ECR |
| **ECR** | Hosts the Docker image |
| **ECS Fargate** | Runs the container — no servers to manage |
| **SNS** | Publishes the summary and fans it out to all subscribers |
| **CloudWatch Logs** | Captures task logs for debugging |
| **IAM** | Task role with `sns:Publish` permission |

---

## Prerequisites

- AWS account with admin access
- An EC2 instance (Amazon Linux 2 recommended) with:
  - Docker installed
  - AWS CLI installed and configured (`aws configure`)
  - Git installed
- A confirmed SNS email subscription

---

## Setup

### 1. Launch and prepare your EC2 instance

SSH into your EC2 instance and install the required tools:

```bash
# Install Docker
sudo yum update -y
sudo yum install docker -y
sudo service docker start
sudo usermod -aG docker ec2-user

# Install Git
sudo yum install git -y

# AWS CLI comes pre-installed on Amazon Linux 2
# Configure it with your credentials
aws configure
# Enter your Access Key ID, Secret Access Key, region (e.g. us-east-1), and output format (json)
```

### 2. Clone the repository

```bash
git clone https://github.com/<your-username>/weeklypulse.git
cd weeklypulse
```

### 3. Create the IAM task role

In the AWS console:

- Go to **IAM → Roles → Create role**
- Trusted entity: **AWS Service → Elastic Container Service Task**
- Attach this inline policy:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": "sns:Publish",
      "Resource": "*"
    }
  ]
}
```

- Name it `weeklyPulse-task-role`

### 4. Create the SNS topic

- Go to **SNS → Topics → Create topic → Standard**
- Name: `WeeklyPulseSummary`
- Copy the **Topic ARN** — you will need it in Step 7
- Add a subscription: **Email → your email address**
- Check your inbox and confirm the subscription

### 5. Create the ECR repository

```bash
aws ecr create-repository --repository-name weekly-pulse --region us-east-1
```

### 6. Build and push the Docker image

Run these from your EC2 instance inside the project folder:

```bash
# Authenticate Docker to ECR
aws ecr get-login-password --region us-east-1 | docker login \
  --username AWS \
  --password-stdin <your-account-id>.dkr.ecr.us-east-1.amazonaws.com

# Build the image
docker build -t weekly-pulse .

# Tag it
docker tag weekly-pulse:latest \
  <your-account-id>.dkr.ecr.us-east-1.amazonaws.com/weekly-pulse:latest

# Push it
docker push \
  <your-account-id>.dkr.ecr.us-east-1.amazonaws.com/weekly-pulse:latest
```

### 7. Create the ECS cluster

- Go to **ECS → Clusters → Create cluster**
- Name: `weeklyPulse-cluster`
- Infrastructure: **AWS Fargate**
- Click Create

### 8. Create the task definition

- Go to **ECS → Task Definitions → Create new**
- Launch type: **Fargate**
- Task role: `weeklyPulse-task-role`
- CPU: `0.25 vCPU` — Memory: `512 MB`
- Container image: your ECR URI from Step 6
- Port: `8000`
- Environment variables:
  - `SNS_TOPIC_ARN` → your topic ARN from Step 4
  - `AWS_REGION` → `us-east-1`

### 9. Run the task manually (test it)

- Go to **ECS → Clusters → weeklyPulse-cluster → Run new task**
- Launch type: **Fargate**
- Select a VPC, subnet, and **enable public IP**
- Click **Run task**

Check **CloudWatch Logs** for the task. You should see:

```
Running weekly job...
Summary ready. Publishing to SNS...
Published to SNS successfully.
```

Then check your inbox — the summary email should arrive within a minute.

### 10. Create the EventBridge schedule

- Go to **EventBridge → Scheduler → Create schedule**
- Name: `weeklyPulse-saturday-trigger`
- Schedule type: **Recurring schedule → Cron**
- Cron expression: `cron(10 13 ? * SAT *)`
- Target: **ECS task**
  - Cluster: `weeklyPulse-cluster`
  - Task definition: your task definition
  - Launch type: Fargate
  - Same VPC and subnet as Step 9

> **Note on the cron:** EventBridge runs in UTC. Lagos (WAT) is UTC+1, so `13:10 UTC = 14:10 WAT`. Adjust the hours value for your timezone.

---

## Running locally

You can test the FastAPI app locally without SNS. If `SNS_TOPIC_ARN` is not set, the app skips the publish step and just prints the summary to the terminal.

```bash
pip install -r requirements.txt
uvicorn main:app --reload
```

Hit `http://localhost:8000/weekly-summary` to see the JSON response.

---

## Environment variables

| Variable | Required | Description |
|---|---|---|
| `SNS_TOPIC_ARN` | Yes (in AWS) | Full ARN of the SNS topic to publish to |
| `AWS_REGION` | No | AWS region (defaults to `us-east-1`) |

---

## Cron expression reference

```
cron(10  13  ?  *  SAT  *)
      │   │  │  │   │    └── Every year
      │   │  │  │   └─────── Saturday
      │   │  │  └─────────── Every month
      │   │  └────────────── Not set (required when DayOfWeek is set)
      │   └───────────────── 1pm UTC (= 2pm WAT)
      └───────────────────── Minute 10
```

---

## Troubleshooting

| Problem | Fix |
|---|---|
| Task fails immediately | Check CloudWatch Logs for the error message |
| `InvalidParameter` on SNS publish | Copy the Topic ARN fresh from SNS console — no quotes or extra spaces |
| Email not arriving | Check SNS subscription is confirmed in the console |
| ECR image not found | Make sure public IP is enabled on the ECS task |
| DummyJSON unreachable | Task needs to be in a public subnet or behind a NAT gateway |
| EventBridge not firing | Verify the cron expression and confirm the rule is enabled |

To verify your SNS ARN is valid before deploying:

```bash
aws sns publish \
  --topic-arn "arn:aws:sns:us-east-1:123456789012:WeeklyPulseSummary" \
  --message "test" \
  --region us-east-1
```

---

## Built with

- [FastAPI](https://fastapi.tiangolo.com) — API framework
- [DummyJSON](https://dummyjson.com) — Mock e-commerce API
- [boto3](https://boto3.amazonaws.com/v1/documentation/api/latest/index.html) — AWS SDK for Python
- [httpx](https://www.python-httpx.org) — Async HTTP client

---

*AWS Cloud Club Training — Serverless Notification Systems*