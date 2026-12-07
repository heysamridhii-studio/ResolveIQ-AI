"""Seeds the admin account (real) and clearly-flagged demo data (is_demo=1). Remove demo data any time: Settings -> Remove demo data."""
import os, random, sqlite3
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash as H
TARGETS = {"Critical": (1, 4), "High": (4, 24), "Medium": (8, 48), "Low": (24, 96)}
DEPTS = ["Billing", "Logistics", "Technical Support", "Accounts", "General"]
CAT_DEPT = {"Payment": "Billing", "Refund": "Billing", "Delivery": "Logistics", "Account": "Accounts", "Technical": "Technical Support", "Product": "General", "Other": "General"}
TPL = [("Payment not successful", "Tried paying via UPI three times, money debited but order not confirmed.", "Payment", "High", "negative"),
 ("Order not delivered", "My order was due 5 days ago and tracking has not updated.", "Delivery", "Medium", "negative"),
 ("Refund not received", "Refund for my cancelled order was promised in 5 days but nothing yet.", "Refund", "High", "negative"),
 ("Wrong item received", "I ordered a blue kettle but received a toaster.", "Product", "Low", "neutral"),
 ("Account login issue", "Cannot log in and the password reset email never arrives.", "Account", "Medium", "neutral"),
 ("App crashes on checkout", "The mobile app closes whenever I tap Pay Now.", "Technical", "High", "negative"),
 ("Change delivery address", "Need to update my address before dispatch.", "Delivery", "Low", "neutral"),
 ("Invoice request", "Please send a GST invoice for last month's order.", "Payment", "Low", "positive"),
 ("Double charge on card", "I was charged twice for a single order.", "Payment", "Critical", "negative"),
 ("Plan upgrade question", "Loved the support! How do I upgrade my plan?", "Account", "Low", "positive")]
KB = [("Payment Gateway Issues", "Payments", "If a payment fails but the amount is debited, the amount is automatically reversed to the source within 5-7 business days. Ask the customer not to retry more than twice. Agents must verify the transaction ID in the gateway dashboard and escalate to Billing if the reversal has not happened after 7 days."),
 ("Refund Process Guide", "Refunds", "Refunds are initiated within 2 business days of approval and reach the original payment method in 5-7 business days. Prepaid orders cancelled before dispatch are refunded in full. Agents must confirm the order ID before approving a refund."),
 ("Shipping & Delivery FAQ", "Shipping", "Standard delivery takes 3-5 business days. Orders delayed beyond 7 days qualify for priority re-dispatch or a refund. Delivery address changes are possible only before the order is dispatched."),
 ("Account Management", "Accounts", "Password reset links expire after 30 minutes. If the email does not arrive, check spam and verify the registered address. After 5 failed logins an account is locked for 15 minutes.")]

def chunk(text, size=800):
    out, cur = [], ""
    for p in [x.strip() for x in text.replace("\r", "").split("\n\n") if x.strip()]:
        while len(p) > size * 1.3: out.append(p[:size]); p = p[size:]
        if len(cur) + len(p) > size and cur: out.append(cur); cur = p
        else: cur = (cur + "\n\n" + p).strip()
    if cur: out.append(cur)
    return out

def seed(path):
    c = sqlite3.connect(path); c.row_factory = sqlite3.Row; ts = lambda d: d.replace(microsecond=0).isoformat(); now = datetime.utcnow()
    if c.execute("select count(*) from users").fetchone()[0]: return
    for d in DEPTS: c.execute("insert into departments(name) values(?)", (d,))
    dep = {r["name"]: r["id"] for r in c.execute("select * from departments")}
    c.execute("insert into users(name,email,pw,role,created) values(?,?,?,?,?)", (os.getenv("ADMIN_NAME", "Super Admin"), os.getenv("ADMIN_EMAIL", "admin@resolveiq.local").lower(), H(os.getenv("ADMIN_PASSWORD", "ChangeMe123!")), "admin", ts(now)))
    if os.getenv("SEED_DEMO", "true").lower() != "true": c.commit(); return
    U = lambda n, e, r, d=None: c.execute("insert into users(name,email,pw,role,department_id,is_demo,created) values(?,?,?,?,?,1,?)", (n, e, H("Demo@1234"), r, dep.get(d), ts(now))).lastrowid
    U("Priya Menon", "manager@resolveiq.demo", "manager", "General")
    agents = {d: U(n, e, "agent", d) for n, e, d in [("Neha Singh", "neha@resolveiq.demo", "Billing"), ("Arjun Mehta", "arjun@resolveiq.demo", "Logistics"), ("Rohan Das", "rohan@resolveiq.demo", "Technical Support"), ("Kavya Nair", "kavya@resolveiq.demo", "Accounts"), ("Imran Khan", "imran@resolveiq.demo", "General")]}
    custs = [U(n, f"{n.split()[0].lower()}@example.com", "customer") for n in ["Rohit Sharma", "Priya Patel", "Amit Kumar", "Sneha Iyer", "Vikram Joshi", "Anita Rao", "Karan Malhotra", "Meera Joshi"]]
    R = random.Random(7)
    for i in range(48):
        s, d, cat, pri, sen = R.choice(TPL)
        st = "Open" if i < 5 else R.choices(["Open", "In Progress", "Pending", "Resolved", "Closed"], [25, 25, 12, 28, 10])[0]
        created = now - (timedelta(minutes=12 + i * 17) if i < 5 else timedelta(hours=R.uniform(.5, 40)) if st in ("Open", "In Progress", "Pending") else timedelta(hours=R.uniform(3, 14 * 24)))
        dn = CAT_DEPT[cat]; asg = agents[dn] if (st != "Open" or R.random() < .5) else None; rh, uh = TARGETS[pri]
        fr = created + timedelta(minutes=R.randint(8, 400)) if st != "Open" else None
        res = created + timedelta(hours=R.uniform(1, uh * 1.3)) if st in ("Resolved", "Closed") else None
        upd = res or fr or created
        tid = c.execute("insert into tickets(subject,description,customer_id,priority,status,category,sentiment,department_id,assignee_id,created,updated,first_response_at,resolved_at,respond_by,due_at,is_demo) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)",
            (s, d, R.choice(custs), pri, st, cat, sen, dep[dn], asg, ts(created), ts(upd), fr and ts(fr), res and ts(res), ts(created + timedelta(hours=rh)), ts(created + timedelta(hours=uh)))).lastrowid
        c.execute("insert into history(ticket_id,action,detail,created) values(?,?,?,?)", (tid, "created", "Ticket created", ts(created)))
        if fr:
            c.execute("insert into comments(ticket_id,user_id,body,internal,created) values(?,?,?,0,?)", (tid, asg or agents["General"], "Thanks for reaching out — we're looking into this and will update you shortly.", ts(fr)))
            c.execute("insert into history(ticket_id,user_id,action,detail,created) values(?,?,?,?,?)", (tid, asg, "status", f"status: Open → {st}", ts(upd)))
    for t, cat, body in KB:
        did = c.execute("insert into kb_docs(title,category,kind,content,is_demo,created) values(?,?,?,?,1,?)", (t, cat, "article", body, ts(now))).lastrowid
        for ch in chunk(body): c.execute("insert into kb_chunks(doc_id,text) values(?,?)", (did, ch))
    c.commit(); c.close()
