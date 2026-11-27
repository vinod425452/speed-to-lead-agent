import os
import json
import requests
from flask import Flask, render_template_string, request
from pydantic import BaseModel, Field
from google import genai
from google.genai import types

app = Flask(__name__)

class LeadQualification(BaseModel):
    customer_name: str = Field(description="Customer ka naam agar diya ho, warna 'Unknown'")
    service_needed: str = Field(description="Client ko kya chahiye")
    budget_or_timeline: str = Field(description="Budget ya kab tak kaam chahiye")
    lead_priority: str = Field(description="HOT, WARM, ya COLD")
    reason: str = Field(description="Priority score dene ka 1-line reason")
    instant_reply_to_customer: str = Field(description="Customer ko bhejne ke liye friendly reply jo call/slot book kare")

HTML_PAGE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>AI Speed-to-Lead & Booking Agent | Instant Lead Qualification & Alerts</title>
    <meta name="description" content="24/7 AI Speed-to-Lead Agent that qualifies incoming website and WhatsApp leads in under 3 seconds, drafts closing replies, and sends instant Telegram alerts.">
    <meta name="keywords" content="AI Speed to Lead Agent, AI Lead Qualification, Automated Appointment Booking, Real Estate AI Agent, Dental Clinic Lead Automation">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>
        body { font-family: system-ui, sans-serif; background: #0f172a; color: #f8fafc; max-width: 720px; margin: 40px auto; padding: 20px; line-height: 1.5; }
        .card { background: #1e293b; padding: 24px; border-radius: 12px; border: 1px solid #334155; margin-bottom: 20px; }
        h1 { margin-top: 0; font-size: 24px; color: #38bdf8; }
        h2 { margin-top: 0; font-size: 18px; color: #e2e8f0; }
        label { display: block; margin: 12px 0 6px; font-weight: 600; color: #cbd5e1; }
        input, textarea { width: 100%; padding: 12px; border-radius: 8px; border: 1px solid #475569; background: #0f172a; color: #fff; font-size: 15px; box-sizing: border-box; }
        button { margin-top: 16px; width: 100%; padding: 14px; background: #2563eb; color: white; border: none; border-radius: 8px; font-size: 16px; font-weight: bold; cursor: pointer; }
        button:hover { background: #1d4ed8; }
        .badge { display: inline-block; padding: 4px 12px; border-radius: 20px; font-weight: bold; font-size: 14px; }
        .HOT { background: #dc2626; color: white; }
        .WARM { background: #d97706; color: white; }
        .COLD { background: #475569; color: white; }
        .reply-box { background: #064e3b; border: 1px solid #10b981; padding: 16px; border-radius: 8px; margin-top: 12px; color: #ecfdf5; }
        .alert-tag { background: #1d4ed8; color: #dbeafe; padding: 8px 12px; border-radius: 6px; font-size: 13px; margin-top: 12px; display: inline-block; }
        .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-top: 12px; }
        .mini-box { background: #0f172a; padding: 12px; border-radius: 8px; border: 1px solid #334155; font-size: 14px; color: #cbd5e1; }
        @media (max-width: 600px) { .grid { grid-template-columns: 1fr; } }
    </style>
</head>
<body>
    <div class="card">
        <h1>⚡ AI Speed-to-Lead & Booking Agent</h1>
        <p style="color:#94a3b8;">Qualifies incoming inquiries in &lt;3 seconds, triggers instant owner alerts, and drafts closing replies.</p>
        <form method="POST">
            <label>Business Name & Niche</label>
            <input type="text" name="business" value="{{ business }}" required>
            
            <label>Incoming Customer Message (Website / WhatsApp)</label>
            <textarea name="message" rows="3" required>{{ message }}</textarea>
            
            <button type="submit">Run AI Agent & Trigger Alert →</button>
        </form>
    </div>

    {% if result %}
    <div class="card">
        <div style="display:flex; justify-content:space-between; align-items:center;">
            <h2 style="margin:0;">CRM Extracted Data</h2>
            <span class="badge {{ result.lead_priority }}">{{ result.lead_priority }} LEAD</span>
        </div>
        <p><strong>Name:</strong> {{ result.customer_name }}</p>
        <p><strong>Need:</strong> {{ result.service_needed }}</p>
        <p><strong>Budget / Timeline:</strong> {{ result.budget_or_timeline }}</p>
        <p><strong>AI Reasoning:</strong> {{ result.reason }}</p>
        
        <label style="color:#34d399;">Auto-Generated Instant Reply (Sent to Customer):</label>
        <div class="reply-box">{{ result.instant_reply_to_customer }}</div>

        {% if telegram_sent %}
        <div class="alert-tag">✅ Live Owner Alert Dispatched to Telegram</div>
        {% endif %}
    </div>
    {% endif %}

    <div class="card">
        <h2>Why Speed-to-Lead Matters</h2>
        <p style="color:#94a3b8; font-size:14px;">78% of customers buy from the first business that responds. Our AI Speed-to-Lead Agent connects to website forms, WhatsApp, and social ads to qualify buyers and book appointments automatically.</p>
        <div class="grid">
            <div class="mini-box"><strong>🏠 Real Estate Agents</strong><br>Instantly filters pre-approved buyers, budget, and move-in timelines.</div>
            <div class="mini-box"><strong>🦷 Dental & Skin Clinics</strong><br>Qualifies high-value treatments and books consultation slots 24/7.</div>
        </div>
    </div>
</body>
</html>
"""

def send_telegram_alert(business, result):
    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not bot_token or not chat_id:
        return False

    text = (
        f"🚨 *NEW {result['lead_priority']} LEAD ALERT*\n"
        f"🏢 *Business:* {business}\n"
        f"👤 *Name:* {result['customer_name']}\n"
        f"🎯 *Need:* {result['service_needed']}\n"
        f"💰 *Timeline/Budget:* {result['budget_or_timeline']}\n"
        f"💡 *Why:* {result['reason']}\n\n"
        f"💬 *Auto-Reply Drafted:*\n_{result['instant_reply_to_customer']}_"
    )
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    try:
        res = requests.post(url, json={"chat_id": chat_id, "text": text, "parse_mode": "Markdown"}, timeout=5)
        return res.status_code == 200
    except Exception:
        return False

def analyze_lead(business, message):
    client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))
    prompt = f"""
    Tum {business} ke liye ek expert AI Sales & Booking Assistant ho.
    Customer message analyze karo aur structured details nikalo.
    Reply short, friendly, aur action-oriented rakhna taaki customer turant call/slot confirm kare.
    Customer Message: "{message}"
    """
    for model_name in ["gemini-3.5-flash", "gemini-3.5-flash-lite"]:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=LeadQualification,
                    temperature=0.2,
                ),
            )
            return json.loads(response.text)
        except Exception as e:
            last_error = e
    raise last_error

@app.route("/", methods=["GET", "POST"])
def home():
    business = "Prime Realty (Austin Real Estate)"
    message = "Hi, looking for a 3BHK condo under $450k. Moving next month with pre-approved loan."
    result = None
    telegram_sent = False
    if request.method == "POST":
        business = request.form.get("business")
        message = request.form.get("message")
        result = analyze_lead(business, message)
        telegram_sent = send_telegram_alert(business, result)
    return render_template_string(HTML_PAGE, business=business, message=message, result=result, telegram_sent=telegram_sent)

@app.route("/googlee038509d33f251b3.html")
def google_verify():
    return "google-site-verification: googlee038509d33f251b3.html"

if __name__ == "__main__":
    app.run(debug=True, port=5000)
