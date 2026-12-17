C = '<input type="hidden" name="csrf" value="{{ session.csrf }}">'
TEMPLATES = {
"base.html": """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Jumuc</title>
<link href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,400;12..96,800&display=swap" rel="stylesheet">
<style>
:root{--ink:#10302b;--sign:#ffc629;--wall:#eef4f2;--card:#fff;--red:#b83227}
*{box-sizing:border-box}body{margin:0;background:var(--wall);color:var(--ink);font:16px/1.5 'Bricolage Grotesque',system-ui,sans-serif}
header{background:var(--ink);padding:12px 16px;display:flex;flex-wrap:wrap;gap:14px;align-items:center}
header a,header button{color:#fff;background:none;border:0;padding:0;text-decoration:none;font:inherit;width:auto;margin:0}
header .logo{color:var(--sign);font-weight:800;font-size:1.3rem;margin-right:auto}
main{max-width:760px;margin:auto;padding:16px}h1{font-size:clamp(1.8rem,7vw,3rem);line-height:1.05;margin:12px 0}
input,select,textarea,button{font:inherit;width:100%;padding:11px;margin:5px 0;border:2px solid var(--ink);border-radius:6px;background:#fff;color:var(--ink)}
button{background:var(--sign);font-weight:800;cursor:pointer}
.item{background:var(--card);border-left:10px solid var(--sign);padding:12px 16px;margin:12px 0;display:block;color:inherit;text-decoration:none}
.item h3{margin:0}img{width:120px;height:120px;object-fit:cover;border-radius:8px;margin:4px}.avatar{width:64px;height:64px;border-radius:50%;float:right}.flash{background:var(--sign);padding:10px}
:focus-visible{outline:3px solid var(--red)}
</style>
<header><a class="logo" href="/">Jumuc</a><a href="/offer">Offer a service</a>
{% if g.user %}<a href="/profile">Profile</a><a href="/bookings">Bookings</a>{% if g.user.is_admin %}<a href="/admin">Admin</a>{% endif %}
<form method="post" action="/logout">""" + C + """<button>Log out</button></form>
{% else %}<a href="/login">Log in</a><a href="/register">Sign up</a>{% endif %}</header>
<main>{% for m in get_flashed_messages() %}<p class="flash">{{ m }}</p>{% endfor %}
{% block body %}{% endblock %}</main></html>""",

"home.html": """{% extends "base.html" %}{% block body %}
<h1>Find a trusted fundi near you</h1>
<form><select name="service"><option value="">All services</option>
{% for s in services %}<option {{ 'selected' if s==service }}>{{ s }}</option>{% endfor %}</select>
<input name="town" value="{{ town }}" placeholder="Town or estate, e.g. Meru"><button>Search</button></form>
{% for p in rows %}<a class="item" href="/provider/{{ p.user_id }}">{% if p.avatar %}<img class="avatar" src="/uploads/{{ p.avatar }}" alt="">{% endif %}<h3>{{ p.business }}</h3>
{{ p.service }} in {{ p.town }}<br>From KSh {{ "{:,}".format(p.price) }}.
{{ '%s★ (%s)'|format(p.stars,p.reviews) if p.reviews else 'No reviews yet' }}</a>
{% else %}<p>No providers match yet. Try another town, or <a href="/offer">list your own service</a>.</p>{% endfor %}
{% endblock %}""",

"auth.html": """{% extends "base.html" %}{% block body %}
<h1>{{ 'Sign up' if signup else 'Log in' }}</h1><form method="post">""" + C + """
{% if signup %}<input name="name" placeholder="Full name" required>{% endif %}
<input name="phone" type="tel" placeholder="Phone, e.g. 0712 345678" required>
<input name="password" type="password" placeholder="Password" required>
<button>{{ 'Sign up' if signup else 'Log in' }}</button></form>{% endblock %}""",

"offer.html": """{% extends "base.html" %}{% block body %}<h1>Your service listing</h1>
{% if p %}<p>Status: {{ 'live' if p.verified else 'waiting for verification' }}</p>{% endif %}
<form method="post">""" + C + """
<input name="business" placeholder="Business name" value="{{ p.business if p }}" required>
<select name="service">{% for s in services %}<option {{ 'selected' if p and p.service==s }}>{{ s }}</option>{% endfor %}</select>
<input name="town" placeholder="Town or estate" value="{{ p.town if p }}" required>
<input name="price" type="number" min="1" placeholder="Starting price (KSh)" value="{{ p.price if p }}" required>
<textarea name="about" placeholder="What you do and your experience" required>{{ p.about if p }}</textarea>
<button>Save listing</button></form>{% endblock %}""",

"provider.html": """{% extends "base.html" %}{% block body %}<h1>{{ p.business }}</h1>
<p>{{ p.service }} in {{ p.town }}. From KSh {{ "{:,}".format(p.price) }}.</p><p>{{ p.about }}</p>
{% for i in photos %}<img src="/uploads/{{ i.name }}" alt="{{ 'Profile photo' if i.kind=='avatar' else 'Work photo' }}">{% endfor %}
<h2>Request a booking</h2><form method="post">""" + C + """
<input name="day" type="date" min="{{ today }}" required>
<input name="location" placeholder="Where should they come?" required>
<textarea name="details" placeholder="Describe the job" required></textarea>
<button>Send request</button></form><h2>Reviews</h2>
{% for r in reviews %}<div class="item">{{ r.rating }}★ {{ r.name }}<br>{{ r.review }}</div>
{% else %}<p>No reviews yet.</p>{% endfor %}{% endblock %}""",

"bookings.html": """{% extends "base.html" %}{% block body %}<h1>Bookings</h1>
{% for b in rows %}{% set mine = b.customer_id==g.user.id %}<div class="item">
<h3>{{ b.business if mine else b.customer }}</h3>{{ b.day }}, {{ b.location }}. <b>{{ b.status }}</b>
<p>{{ b.details }}</p>
{% if b.status in ['accepted','completed'] %}{% set ph = b.provider_phone if mine else b.customer_phone %}
<a href="tel:+{{ ph }}">Call</a> or <a href="https://wa.me/{{ ph }}">WhatsApp</a>{% endif %}
{% if mine %}{% set acts = [('cancelled','Cancel')] if b.status in ['pending','accepted'] else [] %}
{% elif b.status=='pending' %}{% set acts = [('accepted','Accept'),('declined','Decline')] %}
{% elif b.status=='accepted' %}{% set acts = [('completed','Mark completed')] %}
{% else %}{% set acts = [] %}{% endif %}
{% for a,label in acts %}<form method="post" action="/bookings/{{ b.id }}/{{ a }}">""" + C + """<button>{{ label }}</button></form>{% endfor %}
{% if mine and b.status=='completed' and not b.rating %}
<form method="post" action="/bookings/{{ b.id }}/review">""" + C + """
<select name="rating">{% for n in [5,4,3,2,1] %}<option value="{{ n }}">{{ n }} stars</option>{% endfor %}</select>
<input name="review" placeholder="How was the job?"><button>Post review</button></form>{% endif %}</div>
{% else %}<p>No bookings yet. <a href="/">Find a service</a>.</p>{% endfor %}{% endblock %}""",

"profile.html": """{% extends "base.html" %}{% block body %}<h1>Your profile</h1>
<form method="post" enctype="multipart/form-data">""" + C + """
<input name="name" value="{{ g.user.name }}" required>
<label>Profile photo<input name="avatar" type="file" accept="image/jpeg,image/png,image/webp"></label>
{% if is_provider %}<label>Add a photo of your work<input name="work" type="file" accept="image/jpeg,image/png,image/webp"></label>
<p>New photos hide your listing until an admin checks them.</p>{% endif %}
<button>Save profile</button></form>
{% for i in photos %}<form method="post">""" + C + """<img src="/uploads/{{ i.name }}" alt="{{ i.kind }} photo">
<button name="remove" value="{{ i.name }}">Remove</button></form>{% endfor %}{% endblock %}""",

"admin.html": """{% extends "base.html" %}{% block body %}<h1>Verify providers</h1>
{% for p in rows %}<div class="item"><h3>{{ p.business }}</h3>{{ p.service }}, {{ p.town }}, +{{ p.phone }}
<p>{{ p.about }}</p>{% for i in photos_of(p.user_id) %}<img src="/uploads/{{ i.name }}" alt="">{% endfor %}<form method="post">""" + C + """<input type="hidden" name="id" value="{{ p.user_id }}">
<input type="hidden" name="verified" value="{{ 0 if p.verified else 1 }}">
<button>{{ 'Hide listing' if p.verified else 'Verify' }}</button></form></div>
{% else %}<p>No listings yet.</p>{% endfor %}{% endblock %}""",
}
