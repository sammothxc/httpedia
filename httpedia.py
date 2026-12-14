import os
import requests
import re
import socketserver
import textwrap
import time
import threading
import logging
import unicodedata
from logging import StreamHandler
from urllib.parse import quote, quote_plus, unquote, urlparse
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask import Flask, Response, request, redirect
from markupsafe import escape
from bs4 import BeautifulSoup, Comment
from dotenv import load_dotenv
from PIL import Image
from io import BytesIO


load_dotenv()


MAX_QUERY_LENGTH = 500
MAX_IMAGES = 10
RESULTS_PER_PAGE = 10
MAX_PAGES = 50
SESSION_TTL = 3600
SESSION_PRUNE_INTERVAL = 300




WIKIPEDIA_HOST = 'en.wikipedia.org'
WIKIPEDIA_BASE = f'https://{WIKIPEDIA_HOST}'


# shown on the home page of both the web and gopher front ends
POPULAR_ARTICLES = [
    'Embeddable_Linux_Kernel_Subset',
    'World_Wide_Web',
    'Compaq_Portable',
    'IBM_PC',
    'Apple_II',
]


# set GOPHER_HOST to turn on the gopher server (see the Gopher section below)
GOPHER_HOST = os.environ.get('GOPHER_HOST', '')
GOPHER_PORT = int(os.environ.get('GOPHER_PORT', '70'))
# where gopher menus send people for the web version; its host usually isn't GOPHER_HOST
WEB_URL = os.environ.get('WEB_URL', 'http://httpedia.com/')


UNWANTED_SELECTORS = [
    'script', 'style', 'img', 'figure', 'table',
    '.infobox', '.navbox', '.sidebar', '.mw-editsection',
    '.reference', '.reflist', '.thumb', '.mw-empty-elt',
    '.noprint', '.mw-jump-link', '.toc', '#coordinates',
    '.hatnote', '.shortdescription', '.mbox-small',
    '.ambox', '.cmbox', '.fmbox', '.imbox', '.ombox', '.tmbox',
    '.portal', '.sistersitebox', '.noexcerpt',
    '.mw-references-wrap', '.refbegin', '.refend',
    '.navbox-styles', '.catlinks', '.mw-authority-control',
    '.Inline-Template', '.Template-Fact',
]


DEFAULTS = {
    'skin': 'light',
    'img': '1',
}


HEADERS = {
    'User-Agent': 'HTTPedia/1.0 (https://httpedia.samwarr.dev; minimal Wikipedia proxy for vintage browsers)'
}


DOCTYPE = '<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 3.2 Final//EN">'


META = '<meta http-equiv="Content-Type" content="text/html; charset=utf-8">'


BODY_STYLES = {
    'light': 'bgcolor="#ffffff" text="#000000" link="#0000ee" vlink="#551a8b"',
    'dark': 'bgcolor="#1a1a1a" text="#e0e0e0" link="#6db3f2" vlink="#a0a0ff"'
}


HEADER = '''<center>
<h1>HTTPedia</h1>
<small>
Basic HTML Wikipedia proxy for retro computers. Built by 
<a href="https://github.com/sammothxc/httpedia">
<b>sammothxc</b></a>, 2026.
</small>
<hr>
<small><a href="/{home_query}">Home/Search</a> | 
<a href="{skin_toggle_url}">{skin_toggle_text}</a> | 
<a href="{img_toggle_url}">{img_toggle_text}</a> | 
<a href="https://ko-fi.com/sammothxc">Keep it running</a>
</small>
</center>
<hr>'''


FOOTER = '''<hr>
<center>
<small>
Content sourced from <a href="{wikipedia_url}">this Wikipedia page</a> under 
<a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a>.
Donations support HTTPedia hosting, not Wikipedia.
</small>
<br>
</center>'''


HOME_TEMPLATE = '''{doctype}
<html>
<head>
{meta}
<title>HTTPedia - Wikipedia for Retro Computers</title>
</head>
<body {body_style}>
<center>
<small>
<a href="/?{skin_toggle_params}">{skin_toggle_text}</a> | 
<a href="/?{img_toggle_params}">{img_toggle_text}</a> | 
<a href="https://ko-fi.com/sammothxc">Keep it running</a>
</small>
<hr>
<br>
{logo}
<small>
Basic HTML Wikipedia proxy for retro computers. Built by 
<a href="https://github.com/sammothxc/httpedia">
<b>sammothxc</b></a>, 2026.
</small>
<br>
<br>
<form action="/search" method="get">
<input type="text" name="{input_name}" size="30">
<input type="submit" value="Search">
</form>
<br>
<a href="/about?{prefs_string}">What is HTTPedia?</a>{gopher_link}
<br><br>
<hr>
<h3>Popular Links</h3>
<p>
{popular_links}
</p>
<h3>Other Retro-Friendly Sites</h3>
<p>
<a href="http://frogfind.com">FrogFind</a> | 
<a href="http://68k.news">68k.news</a> | 
<a href="http://textfiles.com/">textfiles.com</a>*
</p>
</center>
</body>
</html>'''


ABOUT_TEMPLATE = '''{doctype}
<html>
<head>
{meta}
<title>What is HTTPedia?</title>
</head>
<body {body_style}>
{header}
{content}
</body>
</html>'''


PAGE_TEMPLATE = '''{doctype}
<html>
<head>
{meta}
<title>{title_text} - HTTPedia</title>
</head>
<body {body_style}>
{header}
{content}
{footer}
</body>
</html>'''


GATE_TEMPLATE = '''{doctype}
<html>
<head>
{meta}
<title>One More Step - HTTPedia</title>
</head>
<body {body_style}>
<center>
<h1>HTTPedia</h1>
<hr>
<h2>One More Step</h2>
<p>HTTPedia is being flooded by bots, so please only press the button if you're a human.<br>
You will only need to do this about once an hour.</p>
<form action="{action}" method="get">
<input type="text" name="{input_name}" value="{value}" size="30">
<input type="submit" value="{button}">
</form>
</center>
</body>
</html>'''


ERROR_TEMPLATE = '''{doctype}
<html>
<head>
{meta}
<title>Error - HTTPedia</title>
</head>
<body>
<h1>Error</h1>
<p>{message}</p>
<p><a href="/">Home</a></p>
</body>
</html>'''


stream_handler = StreamHandler()
stream_handler.setFormatter(logging.Formatter('%(asctime)s - %(message)s'))
stream_handler.setLevel(logging.INFO)

access_logger = logging.getLogger('httpedia.access')
access_logger.setLevel(logging.INFO)
access_logger.addHandler(stream_handler)
# 'httpedia.access' is a child of app.logger ('httpedia'), don't double-log through it
access_logger.propagate = False

app = Flask(__name__)
# flask defaults static files to no-cache, which makes cloudflare go back to us every time
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 31536000

def get_client_ip():
    # behind the cloudflare tunnel, remote_addr is always cloudflared
    return request.headers.get('Cf-Connecting-IP') or get_remote_address()


limiter = Limiter(
    key_func=get_client_ip,
    default_limits=["2 per second"],
    storage_uri="memory://"
)
limiter.init_app(app)


# IPs that submitted a form (search or the gate's Continue) in the last hour.
# lives in process memory, so gunicorn must run a single worker (threads are fine)
sessions = {}
sessions_lock = threading.Lock()
sessions_last_prune = time.monotonic()


def start_session(ip):
    with sessions_lock:
        sessions[ip] = time.monotonic()


def has_session(ip):
    global sessions_last_prune
    now = time.monotonic()
    with sessions_lock:
        if now - sessions_last_prune > SESSION_PRUNE_INTERVAL:
            for stale_ip in [k for k, seen in sessions.items() if now - seen > SESSION_TTL]:
                del sessions[stale_ip]
            sessions_last_prune = now

        seen = sessions.get(ip)
        if seen is None or now - seen > SESSION_TTL:
            sessions.pop(ip, None)
            return False
        # sliding window, so long reading sessions don't get cut off
        sessions[ip] = now
        return True

Image.MAX_IMAGE_PIXELS = 10000000


@app.after_request
def set_security_headers(resp):
    resp.headers['Content-Security-Policy'] = (
        "default-src 'self'; img-src 'self' data:; "
        "style-src 'self' 'unsafe-inline'; script-src 'none'"
    )
    resp.headers['X-Content-Type-Options'] = 'nosniff'
    return resp


def get_prefs():
    skin = request.args.get('skin', 'light')
    img = request.args.get('img', '1')
    # planned prefs:
    # lang = request.args.get('lang', 'en')
    skin, img = validate_prefs(skin, img)
    return {'skin': skin, 'img': img}


def validate_prefs(skin, img):
    if skin not in ('light', 'dark'):
        skin = 'light'
    if img not in ('0', '1', 'a'):
        img = '1'
    return skin, img


# i am pretty proud of this workaround for not being able to use `input type="hidden"` in Microweb
FORM_INPUTS = {
    'q_dark_noimg': ('dark', '0'),
    'q_dark_allimg': ('dark', 'a'),
    'q_dark': ('dark', '1'),
    'q_noimg': ('light', '0'),
    'q_allimg': ('light', 'a'),
    'q': ('light', '1'),
}


def get_form_input():
    for name, (skin, img) in FORM_INPUTS.items():
        value = request.args.get(name)
        if value is not None:
            return value, skin, img
    return None, 'light', '1'


def build_input_name(prefs):
    for name, (skin, img) in FORM_INPUTS.items():
        if (skin, img) == (prefs['skin'], prefs['img']):
            return name
    return 'q'


def build_prefs_string(prefs):
    non_default = {k: v for k, v in prefs.items() if v != DEFAULTS.get(k)}
    if not non_default:
        return ''
    return '&'.join(f'{k}={v}' for k, v in non_default.items())


def get_skin_toggle(prefs):
    new_prefs = prefs.copy()
    if prefs['skin'] == 'light':
        new_prefs['skin'] = 'dark'
        text = 'Theme: Light'
    else:
        new_prefs['skin'] = 'light'
        text = 'Theme: Dark'
    return build_prefs_string(new_prefs), text


def get_img_toggle(prefs):
    new_prefs = prefs.copy()
    current = prefs['img']
    
    # one -> none -> all, so a machine that chokes on images never has to load all of them to get to none
    if current == '1':
        new_prefs['img'] = '0'
        text = 'Images: One'
    elif current == '0':
        new_prefs['img'] = 'a'
        text = 'Images: None'
    else:
        new_prefs['img'] = '1'
        text = 'Images: All'
    
    return build_prefs_string(new_prefs), text


def build_toggle_url(base_path, toggle_params, extra_params=''):
    params = toggle_params
    if extra_params:
        if params:
            params = f'{params}&{extra_params}'
        else:
            params = extra_params
    if params:
        return f'{base_path}?{params}'
    return base_path


def render_header(base_path, prefs, extra_params=''):
    prefs_string = build_prefs_string(prefs)
    skin_toggle_params, skin_toggle_text = get_skin_toggle(prefs)
    img_toggle_params, img_toggle_text = get_img_toggle(prefs)
    
    home_query = f'?{prefs_string}' if prefs_string else ''
    
    skin_toggle_url = build_toggle_url(base_path, skin_toggle_params, extra_params)
    img_toggle_url = build_toggle_url(base_path, img_toggle_params, extra_params)
    
    return HEADER.format(
        home_query=home_query,
        skin_toggle_url=skin_toggle_url,
        skin_toggle_text=skin_toggle_text,
        img_toggle_url=img_toggle_url,
        img_toggle_text=img_toggle_text,
    )


def extract_image_path(src):
    # Wikipedia now serves thumbnails from thumb.wikimedia.org with tracking
    # query params (?utm_source=...); accept both hosts and drop the query
    parsed = urlparse(src)
    if parsed.netloc not in ('upload.wikimedia.org', 'thumb.wikimedia.org'):
        return None, None
    path = parsed.path

    if '/commons/' in path:
        img_path = path.split('/commons/')[-1]
        prefix = ''
    elif '/en/' in path:
        img_path = path.split('/en/')[-1]
        prefix = 'en/'
    else:
        return None, None

    if not re.match(r'^[a-zA-Z0-9/_.-]+$', img_path) or '..' in img_path:
        return None, None
    
    return prefix, img_path


def find_article_images(content, limit=MAX_IMAGES):
    # returns [(path under /img/, alt text or None)], skipping icons and duplicates
    images = []
    seen_paths = set()

    for img_tag in content.find_all('img', src=True):
        if len(images) >= limit:
            break

        src = img_tag.get('src', '')
        prefix, img_path = extract_image_path(src)

        if img_path is None:
            continue

        full_path = f'{prefix}{img_path}'
        if full_path in seen_paths:
            continue
        seen_paths.add(full_path)

        width = img_tag.get('width', '')
        height = img_tag.get('height', '')
        try:
            if width and int(width) < 50:
                continue
            if height and int(height) < 50:
                continue
        except ValueError:
            pass

        images.append((full_path, img_tag.get('alt') or None))

    return images


def extract_article_images(content, title_text, mode, max_images=MAX_IMAGES):
    if mode == '0':
        return '', ''

    limit = 1 if mode == '1' else max_images
    images = [
        f'<img src="/img/{path}" alt="{escape(alt or title_text)}">'
        for path, alt in find_article_images(content, limit)
    ]

    if not images:
        return '', ''
    
    hero_html = f'<center>{images[0]}</center><br>'
    
    if len(images) > 1:
        gallery_images = ' '.join(images[1:])
        gallery_html = f'<h2>More Images</h2><br><br>{gallery_images}'
    else:
        gallery_html = ''
    
    return hero_html, gallery_html


def extract_infobox_items(content):
    infobox = content.find(['table', 'div'], class_=re.compile(r'infobox'))
    if not infobox:
        return []

    items = []
    
    rows = infobox.find_all('tr')
    for row in rows:
        label_cell = row.find(['th'], class_=re.compile(r'infobox-label'))
        data_cell = row.find(['td'], class_=re.compile(r'infobox-data'))
        
        if not label_cell:
            label_cell = row.find('th')
        if not data_cell:
            data_cell = row.find('td')
        
        if label_cell and data_cell:
            label = clean_text(label_cell.get_text())
            value = clean_text(data_cell.get_text())
            
            if label and value:
                items.append((label, value))

    return items


def extract_infobox(content):
    items = extract_infobox_items(content)
    if not items:
        return ''
    
    html = '<ul>\n'
    for label, value in items:
        html += f'<li><b>{escape(label)}:</b> {escape(value)}</li>\n'
    html += '</ul>\n<hr>\n'
    
    return html


ROBOTS_TXT = """\
User-agent: SemrushBot
Disallow: /

User-agent: SemrushBot-BA
Disallow: /

User-agent: SemrushBot-SI
Disallow: /

User-agent: SemrushBot-SWA
Disallow: /

User-agent: SemrushBot-OCOB
Disallow: /

User-agent: SemrushBot-FT
Disallow: /

User-agent: SemrushBot-ESI
Disallow: /

User-agent: SiteAuditBot
Disallow: /

User-agent: SplitSignalBot
Disallow: /

User-agent: RyteBot
Disallow: /

User-agent: *
Allow: /$
Allow: /about$
Allow: /static/
Allow: /favicon.ico
Disallow: /
"""


@app.route('/robots.txt')
@limiter.exempt
def robots():
    return Response(ROBOTS_TXT, mimetype='text/plain')


@app.route('/favicon.ico')
@limiter.exempt
def favicon():
    return app.send_static_file('favicon.ico')


@app.route('/')
def home():
    prefs = get_prefs()
    skin = prefs['skin']
    img = prefs['img']
    prefs_string = build_prefs_string(prefs)
    skin_toggle_params, skin_toggle_text = get_skin_toggle(prefs)
    img_toggle_params, img_toggle_text = get_img_toggle(prefs)

    if img != '0':
        logo_file = 'httpedia-logo-dark.gif' if skin == 'dark' else 'httpedia-logo.gif'
        logo = f'<img src="/static/{logo_file}" alt="HTTPedia Logo" width="323" height="65"><br>'
    else:
        logo = '<h1>HTTPedia</h1>'

    input_name = build_input_name(prefs)

    def build_link(path, text):
        url = f'{path}?{prefs_string}' if prefs_string else path
        return f'<a href="{url}">{text}</a>'

    popular_links = [
        build_link(f'/wiki/{slug}', slug.replace('_', ' ')) for slug in POPULAR_ARTICLES
    ]

    return HOME_TEMPLATE.format(
        doctype=DOCTYPE,
        meta=META,
        body_style=BODY_STYLES.get(skin, BODY_STYLES['light']),
        prefs_string=prefs_string,
        skin_toggle_params=skin_toggle_params,
        skin_toggle_text=skin_toggle_text,
        img_toggle_params=img_toggle_params,
        img_toggle_text=img_toggle_text,
        logo=logo,
        gopher_link=f' | <a href="{gopher_url()}">Gopher version</a>' if GOPHER_HOST else '',
        input_name=input_name,
        popular_links=' | \n'.join(popular_links)
    )


@app.route('/search')
def search():
    query, skin, img = get_form_input()

    if request.args.get('skin'):
        skin = request.args.get('skin')
    if request.args.get('img'):
        img = request.args.get('img')
    
    skin, img = validate_prefs(skin, img)
    prefs = {'skin': skin, 'img': img}
    
    if not query:
        prefs_string = build_prefs_string(prefs)
        return redirect(f'/?{prefs_string}' if prefs_string else '/')
    
    if len(query) > MAX_QUERY_LENGTH:
        query = query[:MAX_QUERY_LENGTH]

    # every pagination/toggle link carries page=, a real form submit never does
    if 'page' not in request.args:
        start_session(get_client_ip())

    page = request.args.get('page', '1')
    try:
        page = int(page)
        if page < 1:
            page = 1
        if page > MAX_PAGES:
            page = MAX_PAGES
    except ValueError:
        page = 1
    
    prefs_string = build_prefs_string(prefs)
    
    all_results = search_wikipedia(query)
    total_results = len(all_results)
    total_pages = min((total_results + RESULTS_PER_PAGE - 1) // RESULTS_PER_PAGE, MAX_PAGES)
    
    start_idx = (page - 1) * RESULTS_PER_PAGE
    end_idx = start_idx + RESULTS_PER_PAGE
    results = all_results[start_idx:end_idx]
    
    wikipedia_url = f'{WIKIPEDIA_BASE}/wiki/Special:Search?search={quote_plus(query)}'
    title_text = f'Search: {escape(query)}'

    if not all_results:
        content = '<p>No results found.</p>'
    else:
        content = f'<center><p>Search Results for "{escape(query)}"</p></center><ul>\n'
        for r in results:
            title_slug = quote(r['title'].replace(' ', '_'), safe='')
            url = f'/wiki/{title_slug}?{prefs_string}' if prefs_string else f'/wiki/{title_slug}'
            snippet = r['snippet'] if r['snippet'] else 'No description available.'
            content += f'<li><a href="{url}">{escape(r["title"])}</a> - {escape(snippet)}</li>\n'
        content += '</ul>'
        
        if total_pages > 1:
            content += '<hr><center>Page: '
            for p in range(1, total_pages + 1):
                if p == page:
                    content += f'[{p}] '
                else:
                    page_params = f'q={quote_plus(query)}&page={p}'
                    if prefs_string:
                        page_params += f'&{prefs_string}'
                    content += f'<a href="/search?{page_params}">{p}</a> '
            content += '</center>'

    return PAGE_TEMPLATE.format(
        doctype=DOCTYPE,
        meta=META,
        title_text=title_text,
        body_style=BODY_STYLES.get(skin, BODY_STYLES['light']),
        header=render_header('/search', prefs, f'q={quote_plus(query)}&page={page}'),
        content=content,
        footer=FOOTER.format(wikipedia_url=wikipedia_url),
    )


def search_wikipedia(query, limit=499):
    try:
        resp = requests.get(
            f'{WIKIPEDIA_BASE}/w/api.php',
            # same prefix search as opensearch, but opensearch now always returns
            # empty descriptions, so ask for the short descriptions explicitly
            params={
                'action': 'query',
                'generator': 'prefixsearch',
                'gpssearch': query,
                'gpslimit': limit,
                'prop': 'description',
                'redirects': 1,
                'format': 'json',
                'formatversion': 2,
            },
            headers=HEADERS,
            timeout=10
        )
        resp.raise_for_status()
        data = resp.json()

        # pages come back unordered, 'index' is the search rank
        pages = data.get('query', {}).get('pages', [])
        pages.sort(key=lambda p: p.get('index', 0))

        results = []
        for p in pages:
            results.append({
                'title': p['title'],
                'snippet': p.get('description', '')
            })
        return results

    except Exception as e:
        app.logger.warning(f'Wikipedia search failed: {e}')
        return []


@app.before_request
def require_session():
    # nobody real lands on an article without searching first, so anything that hits
    # Wikipedia without a recent form submit from this IP is almost certainly a bot
    path = request.path
    gated = (
        path.startswith('/wiki/')
        or path.startswith('/img/')
        or (path == '/search' and 'page' in request.args)
    )
    if not gated or has_session(get_client_ip()):
        return None

    if path.startswith('/img/'):
        resp = Response(b'', status=403)
    else:
        resp = Response(render_gate(), mimetype='text/html', status=403)
    # Continue redirects back to this exact URL, so old browsers must not reuse
    # the gate page from cache. Pragma/Expires are for the HTTP/1.0 crowd
    resp.headers['Cache-Control'] = 'no-store, no-cache'
    resp.headers['Pragma'] = 'no-cache'
    resp.headers['Expires'] = 'Thu, 01 Jan 1970 00:00:00 GMT'
    return resp


def render_gate():
    prefs = get_prefs()
    if request.path == '/search':
        action = '/search'
        value = request.args.get('q', '')
        button = 'Search'
    else:
        action = '/go'
        value = (request.view_args or {}).get('title', '').replace('_', ' ')
        button = 'Continue'

    return GATE_TEMPLATE.format(
        doctype=DOCTYPE,
        meta=META,
        body_style=BODY_STYLES.get(prefs['skin'], BODY_STYLES['light']),
        action=action,
        input_name=build_input_name(prefs),
        value=escape(value[:MAX_QUERY_LENGTH]),
        button=button,
    )


@app.route('/go')
def go():
    title, skin, img = get_form_input()
    prefs_string = build_prefs_string({'skin': skin, 'img': img})

    if not title or not title.strip():
        return redirect(f'/?{prefs_string}' if prefs_string else '/')

    start_session(get_client_ip())
    title_slug = quote(title.strip()[:MAX_QUERY_LENGTH].replace(' ', '_'), safe='')
    return redirect(f'/wiki/{title_slug}?{prefs_string}' if prefs_string else f'/wiki/{title_slug}')


class ArticleError(Exception):
    def __init__(self, message, status):
        super().__init__(message)
        self.message = message
        self.status = status


def gopher_url(selector=''):
    port = '' if GOPHER_PORT == 70 else f':{GOPHER_PORT}'
    return f'gopher://{GOPHER_HOST}{port}/1{selector}'


def check_title(title):
    if len(title) > MAX_QUERY_LENGTH:
        raise ArticleError('Article title too long', 400)
    if not re.match(r'^[\w\s\-.,()\'\"&:;!/#+%@]+$', title, re.UNICODE):
        raise ArticleError('Invalid article title', 400)


def fetch_article(title):
    # returns (title_text, content); content still has its infobox and images,
    # call strip_clutter() once those have been pulled out
    check_title(title)

    try:
        resp = requests.get(f'{WIKIPEDIA_BASE}/wiki/{title}', headers=HEADERS, timeout=10)
        resp.raise_for_status()
    except requests.RequestException as e:
        if e.response is not None and e.response.status_code == 404:
            raise ArticleError('Article not found', 404)
        app.logger.error(f'Could not fetch article {title}: {e}')
        raise ArticleError('Could not fetch article. Please try again.', 502)

    soup = BeautifulSoup(resp.text, 'lxml')

    page_title = soup.find('h1', {'id': 'firstHeading'})
    title_text = page_title.get_text() if page_title else title.replace('_', ' ')

    all_outputs = soup.find_all('div', {'class': 'mw-parser-output'})
    content = max(all_outputs, key=lambda div: len(list(div.children))) if all_outputs else None
    if not content:
        app.logger.error(f'Could not parse article {title}: no mw-parser-output')
        raise ArticleError('Could not parse article', 500)

    return title_text, content


def strip_clutter(content):
    for selector in UNWANTED_SELECTORS:
        for tag in content.select(selector):
            tag.decompose()

    for sup in content.find_all('sup', {'class': 'reference'}):
        sup.decompose()


@app.route('/wiki/<path:title>')
def wiki(title):
    prefs = get_prefs()
    skin = prefs['skin']
    img_mode = prefs['img']
    prefs_string = build_prefs_string(prefs)

    try:
        title_text, content = fetch_article(title)
    except ArticleError as e:
        return Response(render_error(e.message), mimetype='text/html'), e.status

    infobox_html = extract_infobox(content)
    hero_image, gallery_html = extract_article_images(content, title_text, img_mode)
    strip_clutter(content)

    body_content = f'<center><h2>{escape(title_text)}</h2></center>'
    body_content += hero_image
    body_content += infobox_html
    body_content += process_content(content, prefs_string)
    body_content += gallery_html

    wikipedia_url = f'{WIKIPEDIA_BASE}/wiki/{quote(title, safe="")}'

    return PAGE_TEMPLATE.format(
        doctype=DOCTYPE,
        meta=META,
        title_text=escape(title_text),
        body_style=BODY_STYLES.get(skin, BODY_STYLES['light']),
        header=render_header(f'/wiki/{quote(title, safe="")}', prefs),
        content=body_content,
        footer=FOOTER.format(wikipedia_url=wikipedia_url),
    )


@app.route('/img/<path:image_path>')
@limiter.limit("10 per second")
def proxy_image(image_path):
    prefs = get_prefs()
    if prefs['img'] == '0':
        return Response(b'GIF89a\x01\x00\x01\x00\x00\x00\x00!', mimetype='image/gif')
    
    image_url = image_url_for(image_path)
    if image_url is None:
        return Response(b'', status=400)

    gif_data = fetch_and_convert_image(image_url)
    if gif_data:
        return Response(gif_data, mimetype='image/gif')
    else:
        return Response(b'', status=404)


@app.route('/about')
def about():
    prefs = get_prefs()
    skin = prefs['skin']

    content = '''
<h2>What is HTTPedia?</h2>
<p>HTTPedia is a lightweight <a href="https://wikipedia.org">Wikipedia.org</a> proxy designed for vintage computers and retro web browsers
that can no longer use most of the modern web as it is.</p>

<p>Modern Wikipedia is filled JavaScript, complex CSS, high-resolution images, and it makes use of lots of 
modern browser features that old machines can't handle. HTTPedia strips all that away and serves clean HTML 3.2 that works 
on browsers from the 1990s and earlier. In addition to cutting down on complexity, HTTPedia is served over HTTP meaning 
there are no minimum HTTPS or TLS requirements.</p>

<h3>Features</h3>
<p>
- No HTTPS required! Works on machines that can't handle modern TLS
- Pure, <a href="https://validator.w3.org/check?uri=http%3A%2F%2Fhttpedia.samwarr.net%2F">
validated HTML 3.2 output</a> (no JavaScript or CSS)<br>
- All images converted to GIFs for compatibility<br>
- Light and dark modes<br>
- Option to load one, all, or disable images entirely<br>
- Works on Netscape, Mosaic, early IE, text browsers, even Microweb on an 8088!<br>
- [COMING SOON] Support for multiple languages
</p>

<h3>So... Why?</h3>
<p>Because old computers deserve to access information too!</p>
<p>Want to help out?
<a href="https://github.com/sammothxc/httpedia">Leave feedback on the project on GitHub</a>
or 
<a href="https://ko-fi.com/sammothxc">donate to keep the server running.</a>
</p>
'''

    return ABOUT_TEMPLATE.format(
        doctype=DOCTYPE,
        meta=META,
        body_style=BODY_STYLES.get(skin, BODY_STYLES['light']),
        header=render_header('/about', prefs),
        content=content,
    )


@app.after_request
def log_response(response):
    asn = request.headers.get('X-ASN', '-')
    client_ip = get_client_ip()
    user_agent = request.headers.get('User-Agent', '-')
    access_logger.info(f'AS{asn} {client_ip} - {request.method} {request.path} - {response.status_code} - "{user_agent}"')
    return response


@app.after_request
def add_security_headers(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    # no csp, it breaks several browsers
    return response


def image_url_for(image_path):
    # maps an /img/ path back to upload.wikimedia.org, or None if it looks off
    if not re.match(r'^[a-zA-Z0-9/_.-]+$', image_path):
        return None
    if '..' in image_path or len(image_path) > 500:
        return None
    if image_path.startswith('en/'):
        return f'https://upload.wikimedia.org/wikipedia/{image_path}'
    return f'https://upload.wikimedia.org/wikipedia/commons/{image_path}'


def fetch_and_convert_image(image_url, max_width=200):
    try:
        resp = requests.get(image_url, headers=HEADERS, timeout=10, stream=True)
        resp.raise_for_status()
        
        content_length = resp.headers.get('Content-Length')
        if content_length and int(content_length) > 5 * 1024 * 1024:
            return None
        
        content = resp.content
        if len(content) > 5 * 1024 * 1024:
            return None
        
        img = Image.open(BytesIO(content))

        if img.mode in ('RGBA', 'P'):
            img = img.convert('RGB')
        
        if img.width > max_width:
            ratio = max_width / img.width
            new_height = int(img.height * ratio)
            img = img.resize((max_width, new_height), Image.LANCZOS)
        
        output = BytesIO()
        img.save(output, format='GIF')
        output.seek(0)
        
        return output.getvalue()
    
    except Exception as e:
        app.logger.debug(f'Image conversion failed for {image_url}: {e}')
        return None


def render_error(message):
    return ERROR_TEMPLATE.format(
        doctype=DOCTYPE,
        meta=META,
        message=escape(message)
    )


def process_content(content, prefs):
    lines = []
    process_element(content, lines, prefs)
    return '\n'.join(lines)


def process_element(element, lines, prefs):
    for child in element.children:
        if child.name == 'p':
            html = process_paragraph(child, prefs)
            if html.strip():
                lines.append(f'<p>{html}</p>')

        elif child.name in ['h2', 'h3', 'h4', 'h5', 'h6']:
            text = clean_text(child.get_text())
            text = re.sub(r'\[edit\]', '', text).strip()
            if text:
                lines.append(f'<{child.name}>{escape(text)}</{child.name}>')

        elif child.name == 'ul':
            list_html = process_list(child, ordered=False, prefs=prefs)
            if list_html:
                lines.append(list_html)

        elif child.name == 'ol':
            list_html = process_list(child, ordered=True, prefs=prefs)
            if list_html:
                lines.append(list_html)

        elif child.name == 'dl':
            for item in child.children:
                if item.name == 'dt':
                    lines.append(f'<p><b>{escape(clean_text(item.get_text()))}</b></p>')
                elif item.name == 'dd':
                    html = process_paragraph(item, prefs)
                    if html.strip():
                        lines.append(f'<p>{html}</p>')

        elif child.name == 'blockquote':
            text = clean_text(child.get_text())
            if text.strip():
                lines.append(f'<blockquote>{escape(text)}</blockquote>')

        elif child.name == 'div':
            if 'mw-heading' in child.get('class', []):
                for h in child.find_all(['h2', 'h3', 'h4', 'h5', 'h6'], recursive=False):
                    text = clean_text(h.get_text())
                    text = re.sub(r'\[edit\]', '', text).strip()
                    if text:
                        lines.append(f'<{h.name}>{escape(text)}</{h.name}>')
            else:
                process_element(child, lines, prefs)

        elif child.name == 'section':
            process_element(child, lines, prefs)


def process_paragraph(element, prefs):
    result = []
    
    for child in element.children:
        if isinstance(child, Comment):
            continue

        if child.name == 'a':
            href = child.get('href', '')
            text = child.get_text()

            if not text.strip():
                continue

            href = normalize_wiki_href(href)

            if is_article_href(href):
                safe_href = escape(href)
                if prefs:
                    result.append(f'<a href="{safe_href}?{prefs}">{escape(text)}</a>')
                else:
                    result.append(f'<a href="{safe_href}">{escape(text)}</a>')
            else:
                # external, namespace (File:/Help:/...), or citation anchor:
                # keep the visible text so the sentence stays intact.
                result.append(escape(text))


        elif child.name == 'b' or child.name == 'strong':
            text = child.get_text()
            if text.strip():
                result.append(escape(text))
        
        elif child.name == 'i' or child.name == 'em':
            text = child.get_text()
            if text.strip():
                result.append(f'<i>{escape(text)}</i>')
        
        elif child.name == 'br':
            result.append('<br>')
        
        elif child.name in ['span', 'small', 'sup', 'sub']:
            result.append(process_paragraph(child, prefs))
        
        elif child.string:
            result.append(escape(re.sub(r'\s+', ' ', child.string)))
        
        elif hasattr(child, 'get_text'):
            result.append(escape(re.sub(r'\s+', ' ', child.get_text())))
    
    text = ''.join(result)
    text = re.sub(r'\[edit\]', '', text)
    text = re.sub(r'\[\d+\]', '', text)
    text = re.sub(r'\[citation needed\]', '', text)
    return text.strip()


def normalize_wiki_href(href):
    # Wikipedia now emits absolute article URLs; normalize to a
    # relative /wiki/ path so internal links still resolve.
    # compare the parsed host exactly, so en.wikipedia.org.evil.com doesn't pass
    parsed = urlparse(href)
    if parsed.netloc:
        if parsed.netloc != WIKIPEDIA_HOST or parsed.scheme not in ('', 'http', 'https'):
            return href
        href = parsed.path
        if parsed.query:
            href += f'?{parsed.query}'
        if parsed.fragment:
            href += f'#{parsed.fragment}'
    return href


def is_article_href(href):
    # main namespace only: File:, Help:, Special: and friends all have a colon
    return href.startswith('/wiki/') and ':' not in href


def process_list(element, ordered=False, prefs=''):
    items = []
    for li in element.find_all('li', recursive=False):
        html = process_paragraph(li, prefs)
        if html.strip():
            items.append(f'<li>{html}</li>')

    if not items:
        return ''

    tag = 'ol' if ordered else 'ul'
    return f'<{tag}>\n' + '\n'.join(items) + f'\n</{tag}>'


def clean_text(text):
    text = re.sub(r'\s+', ' ', text)
    text = re.sub(r'\[edit\]', '', text)
    text = re.sub(r'\[\d+\]', '', text)
    text = re.sub(r'\[citation needed\]', '', text)
    return text.strip()


# === Gopher ===================================================================
# The same stripped-down Wikipedia, for gopher clients (RFC 1436). Articles come
# back as menus (wrapped text, linked articles, GIF images), with a plain text
# version alongside. It runs as a thread inside this process, listening on
# GOPHER_PORT, and only when GOPHER_HOST is set: that's the hostname written into
# every menu line, so it must be the name clients reach this server by.

GOPHER_BIND = '0.0.0.0'
GOPHER_WRAP_WIDTH = 70
GOPHER_MAX_RESULTS = 100
GOPHER_MAX_LINKS = 500
GOPHER_MAX_SELECTOR = 1024
GOPHER_READ_TIMEOUT = 30
GOPHER_MAX_CONNECTIONS = 64

# per-IP token bucket. Behind a TCP tunnel (playit.gg) every client shows up as the
# tunnel agent's IP, so in practice this is one limit for all of gopherspace: high
# enough for real readers, low enough that one crawler can't hammer Wikipedia through us
GOPHER_RATE_BURST = 50
GOPHER_RATE_PER_SECOND = 10
GOPHER_RATE_PRUNE_INTERVAL = 300

GOPHER_ROBOTS_TXT = """\
User-agent: *
Disallow: /wiki/
Disallow: /text/
Disallow: /img/
Disallow: /search
"""


# --- text helpers -------------------------------------------------------------

# vintage clients are ASCII (or a local 8-bit charset at best), so fold
# Wikipedia's typography down to plain ASCII rather than send UTF-8 mojibake
PUNCTUATION = str.maketrans({
    '\u2018': "'", '\u2019': "'", '\u201a': "'", '\u2032': "'",
    '\u201c': '"', '\u201d': '"', '\u201e': '"', '\u2033': '"',
    '\u2010': '-', '\u2011': '-', '\u2012': '-', '\u2013': '-', '\u2212': '-',
    '\u2014': '--', '\u2015': '--',
    '\u2026': '...', '\u2022': '*', '\u00b7': '*', '\u2044': '/',
    '\u00a0': ' ', '\u2009': ' ', '\u200a': ' ', '\u202f': ' ',
    '\u200b': '', '\u200c': '', '\u200d': '', '\ufeff': '',
    '\u00d7': 'x', '\u00b0': ' deg', '\u00bd': '1/2', '\u00bc': '1/4', '\u00be': '3/4',
    '\u00a9': '(c)', '\u00ae': '(R)', '\u2122': '(TM)',
    '\u00df': 'ss', '\u00e6': 'ae', '\u00c6': 'AE', '\u0153': 'oe', '\u0152': 'OE',
    '\u00f8': 'o', '\u00d8': 'O', '\u0142': 'l', '\u0141': 'L', '\u0111': 'd', '\u0110': 'D',
    '\u00fe': 'th', '\u00de': 'Th', '\u00f0': 'd', '\u00d0': 'D',
})


def to_ascii(text):
    text = text.translate(PUNCTUATION)
    text = unicodedata.normalize('NFKD', text)
    text = ''.join(c for c in text if not unicodedata.combining(c))
    return text.encode('ascii', 'replace').decode('ascii')


def display(text):
    # menu display strings can't hold tabs or line breaks; keep leading spaces for indents
    return to_ascii(re.sub(r'[\t\r\n]+', ' ', text))


def wrap(text, indent=''):
    return textwrap.wrap(
        to_ascii(text), GOPHER_WRAP_WIDTH,
        initial_indent=indent, subsequent_indent=' ' * len(indent),
        break_on_hyphens=False,
    ) or ['']


def title_from_slug(slug):
    return unquote(slug).replace('_', ' ')


def selector_for(prefix, title):
    # keep selectors pure ASCII: some old clients mangle 8-bit bytes on the way back
    return prefix + quote(title.replace(' ', '_'), safe='')


def wikipedia_article_url(title):
    return f'{WIKIPEDIA_BASE}/wiki/{quote(title.replace(" ", "_"), safe="")}'


# --- gopher responses ---------------------------------------------------------

class Menu:
    def __init__(self):
        self.lines = []

    def item(self, kind, text, selector, host=None, port=None):
        self.lines.append(f'{kind}{display(text)}\t{selector}\t{host or GOPHER_HOST}\t{port or GOPHER_PORT}')

    def info(self, text=''):
        # 'i' is not in RFC 1436 but every client since the mid-90s knows it
        self.lines.append(f'i{display(text)}\t\tnull.host\t1')

    def paragraph(self, text, indent=''):
        for line in wrap(text, indent):
            self.info(line)

    def error(self, text):
        self.lines.append(f'3{display(text)}\t\tnull.host\t1')

    def url(self, text, href):
        # 'h' with a URL: selector, the convention for links off gopherspace
        self.lines.append(f'h{display(text)}\tURL:{href}\t{GOPHER_HOST}\t{GOPHER_PORT}')

    def render(self):
        return ('\r\n'.join(self.lines) + '\r\n.\r\n').encode('ascii', 'replace')


def text_document(lines):
    # type 0: CRLF lines, leading dots doubled, closed with a lone dot
    body = []
    for line in lines:
        line = to_ascii(line)
        if line.startswith('.'):
            line = '.' + line
        body.append(line)
    return ('\r\n'.join(body) + '\r\n.\r\n').encode('ascii', 'replace')


def error_menu(message):
    menu = Menu()
    menu.error(message)
    menu.item('1', 'HTTPedia home', '')
    return menu.render()


# --- pages --------------------------------------------------------------------

def gopher_home():
    menu = Menu()
    menu.info('HTTPedia')
    menu.info('=' * 8)
    menu.info('Wikipedia for vintage computers, now in gopherspace.')
    menu.info()
    menu.item('7', 'Search Wikipedia', '/search')
    menu.item('0', 'What is HTTPedia?', '/about')
    menu.info()
    menu.info('Popular articles')
    menu.info('-' * 16)
    for slug in POPULAR_ARTICLES:
        menu.item('1', title_from_slug(slug), selector_for('/wiki/', slug))
    menu.info()
    menu.info('Content from Wikipedia under CC BY-SA 4.0.')
    menu.url('HTTPedia on the web', WEB_URL)
    menu.url('HTTPedia source code', 'https://github.com/sammothxc/httpedia')
    return menu.render()


def gopher_about():
    lines = [
        'What is HTTPedia?',
        '=================',
        '',
    ]
    paragraphs = [
        'HTTPedia is a lightweight Wikipedia proxy for vintage computers and '
        'retro clients that can no longer use most of the modern web as it is.',
        'This is its gopher front end. Search from the main menu, and each '
        'article comes back as a menu: its text, the articles it links to, and '
        'its images as small GIFs. Every article also has a plain text version '
        'for clients that would rather save a file.',
        'The same content is on the web at ' + WEB_URL + ' as plain HTML 3.2, '
        'served without HTTPS.',
        'Source code and issues: https://github.com/sammothxc/httpedia',
        'Keep it running: https://ko-fi.com/sammothxc',
        'Content is sourced from Wikipedia under CC BY-SA 4.0. Donations '
        'support HTTPedia hosting, not Wikipedia.',
    ]
    for p in paragraphs:
        lines.extend(wrap(p))
        lines.append('')
    return text_document(lines)


def gopher_search(query):
    query = query.strip()[:MAX_QUERY_LENGTH]
    if not query:
        return gopher_home()

    results = search_wikipedia(query)[:GOPHER_MAX_RESULTS]

    menu = Menu()
    menu.info(f'Search results for "{query}"')
    menu.info()
    if not results:
        menu.info('No results found.')
    for r in results:
        menu.item('1', r['title'], selector_for('/wiki/', r['title']))
        if r['snippet']:
            menu.paragraph(r['snippet'], indent='  ')
    menu.info()
    menu.item('7', 'Search again', '/search')
    menu.item('1', 'HTTPedia home', '')
    return menu.render()


def collect_links(element, links, seen):
    for a in element.find_all('a', href=True):
        href = normalize_wiki_href(a['href'])
        if not is_article_href(href):
            continue
        title = title_from_slug(href[len('/wiki/'):].split('#')[0])
        if title and title not in seen and len(links) < GOPHER_MAX_LINKS:
            seen.add(title)
            links.append(title)


def extract_blocks(element, blocks, links, seen):
    # walks the article the same way the web side's process_element does,
    # producing (kind, text) blocks: kind is a heading tag, 'p', or 'li'
    for child in element.children:
        name = child.name
        if name == 'p':
            text = clean_text(child.get_text())
            if text:
                blocks.append(('p', text))
                collect_links(child, links, seen)

        elif name in ('h2', 'h3', 'h4', 'h5', 'h6'):
            text = clean_text(child.get_text())
            if text:
                blocks.append((name, text))

        elif name in ('ul', 'ol'):
            for li in child.find_all('li', recursive=False):
                text = clean_text(li.get_text())
                if text:
                    blocks.append(('li', text))
            collect_links(child, links, seen)

        elif name == 'dl':
            for item in child.children:
                if item.name in ('dt', 'dd'):
                    text = clean_text(item.get_text())
                    if text:
                        blocks.append(('p', text))
            collect_links(child, links, seen)

        elif name == 'blockquote':
            text = clean_text(child.get_text())
            if text:
                blocks.append(('quote', text))
                collect_links(child, links, seen)

        elif name == 'div':
            if 'mw-heading' in child.get('class', []):
                for h in child.find_all(['h2', 'h3', 'h4', 'h5', 'h6'], recursive=False):
                    text = clean_text(h.get_text())
                    if text:
                        blocks.append((h.name, text))
            else:
                extract_blocks(child, blocks, links, seen)

        elif name == 'section':
            extract_blocks(child, blocks, links, seen)


def load_article(title):
    title_text, content = fetch_article(quote(title.replace(' ', '_'), safe='/'))
    infobox = extract_infobox_items(content)
    images = find_article_images(content, MAX_IMAGES)
    strip_clutter(content)
    blocks, links = [], []
    extract_blocks(content, blocks, links, set())
    return title_text, infobox, images, blocks, links


def block_lines(kind, text):
    if kind in ('h2', 'h3', 'h4', 'h5', 'h6'):
        heading = to_ascii(text)
        underline = '=' if kind == 'h2' else '-'
        return ['', heading, underline * min(len(heading), GOPHER_WRAP_WIDTH)]
    if kind == 'li':
        return wrap(text, indent='  * ')
    if kind == 'quote':
        return wrap(text, indent='    ')
    return [''] + wrap(text)


def article_menu(title):
    title_text, infobox, images, blocks, links = load_article(title)

    menu = Menu()
    menu.info(title_text)
    menu.info('=' * min(len(display(title_text)), GOPHER_WRAP_WIDTH))
    menu.item('0', 'Plain text version', selector_for('/text/', title))
    for path, alt in images[:1]:
        menu.item('g', f'Image: {alt or title_text}', f'/img/{path}')

    if infobox:
        menu.info()
        for label, value in infobox:
            menu.paragraph(f'{label}: {value}', indent='  ')

    for kind, text in blocks:
        for line in block_lines(kind, text):
            menu.info(line)

    if len(images) > 1:
        menu.info()
        menu.info('More images')
        menu.info('-' * 11)
        for path, alt in images[1:]:
            menu.item('g', alt or title_text, f'/img/{path}')

    if links:
        menu.info()
        menu.info('Linked articles')
        menu.info('-' * 15)
        for link in links:
            menu.item('1', link, selector_for('/wiki/', link))

    menu.info()
    menu.info('Content from Wikipedia under CC BY-SA 4.0.')
    menu.url('This article on Wikipedia', wikipedia_article_url(title))
    menu.item('7', 'Search Wikipedia', '/search')
    menu.item('1', 'HTTPedia home', '')
    return menu.render()


def article_text(title):
    title_text, infobox, _images, blocks, _links = load_article(title)

    heading = to_ascii(title_text)
    lines = [heading, '=' * min(len(heading), GOPHER_WRAP_WIDTH)]
    if infobox:
        lines.append('')
        for label, value in infobox:
            lines.extend(wrap(f'{label}: {value}', indent='  '))
    for kind, text in blocks:
        lines.extend(block_lines(kind, text))
    lines += [
        '',
        '-' * GOPHER_WRAP_WIDTH,
        'Content from Wikipedia under CC BY-SA 4.0:',
        wikipedia_article_url(title),
    ]
    return text_document(lines)


def gopher_image(path):
    image_url = image_url_for(path)
    if image_url is None:
        return error_menu('Invalid image')
    gif = fetch_and_convert_image(image_url)
    if gif is None:
        return error_menu('Image not found')
    # binary types are sent raw, the closed connection marks the end
    return gif


def gopher_route(selector, query):
    if selector in ('', '/'):
        return gopher_home()
    if selector == '/about':
        return gopher_about()
    if selector in ('robots.txt', '/robots.txt'):
        return GOPHER_ROBOTS_TXT.replace('\n', '\r\n').encode('ascii')
    if selector == '/search':
        return gopher_search(query)
    if selector.startswith('/wiki/'):
        return article_menu(title_from_slug(selector[len('/wiki/'):]))
    if selector.startswith('/text/'):
        return article_text(title_from_slug(selector[len('/text/'):]))
    if selector.startswith('/img/'):
        return gopher_image(selector[len('/img/'):])
    return error_menu('Not found')


# --- server -------------------------------------------------------------------

gopher_buckets = {}
gopher_buckets_lock = threading.Lock()
gopher_buckets_last_prune = time.monotonic()
gopher_slots = threading.BoundedSemaphore(GOPHER_MAX_CONNECTIONS)


def gopher_allow(ip):
    global gopher_buckets_last_prune
    now = time.monotonic()
    with gopher_buckets_lock:
        if now - gopher_buckets_last_prune > GOPHER_RATE_PRUNE_INTERVAL:
            full_after = GOPHER_RATE_BURST / GOPHER_RATE_PER_SECOND
            for stale_ip in [k for k, (_, seen) in gopher_buckets.items() if now - seen > full_after]:
                del gopher_buckets[stale_ip]
            gopher_buckets_last_prune = now

        tokens, seen = gopher_buckets.get(ip, (GOPHER_RATE_BURST, now))
        tokens = min(GOPHER_RATE_BURST, tokens + (now - seen) * GOPHER_RATE_PER_SECOND)
        if tokens < 1:
            gopher_buckets[ip] = (tokens, now)
            return False
        gopher_buckets[ip] = (tokens - 1, now)
        return True


def decode_request(raw):
    try:
        return raw.decode('utf-8')
    except UnicodeDecodeError:
        # older clients send their local 8-bit charset; Latin-1 is the usual guess
        return raw.decode('latin-1')


class GopherHandler(socketserver.StreamRequestHandler):
    timeout = GOPHER_READ_TIMEOUT

    def handle(self):
        ip = self.client_address[0]
        if not gopher_slots.acquire(blocking=False):
            self.send(error_menu('Server busy, please try again shortly'))
            return
        try:
            self.serve(ip)
        finally:
            gopher_slots.release()

    def serve(self, ip):
        try:
            raw = self.rfile.readline(GOPHER_MAX_SELECTOR + 1)
        except OSError:
            return
        if len(raw) > GOPHER_MAX_SELECTOR:
            self.send(error_menu('Request too long'))
            self.log(ip, '-', 'too-long', 0)
            return

        # selector<TAB>search terms<TAB>gopher+ flags: only the first two matter here
        fields = decode_request(raw).rstrip('\r\n').split('\t')
        selector = fields[0]
        query = fields[1] if len(fields) > 1 else ''

        if not gopher_allow(ip):
            body = error_menu('Too many requests, please slow down')
            status = 'rate-limited'
        else:
            try:
                body = gopher_route(selector, query)
                status = 'ok'
            except ArticleError as e:
                body = error_menu(e.message)
                status = str(e.status)
            except Exception:
                app.logger.exception(f'Error serving {selector!r}')
                body = error_menu('Something went wrong, please try again')
                status = 'error'

        self.send(body)
        self.log(ip, selector, status, len(body))

    def send(self, body):
        try:
            self.wfile.write(body)
        except OSError:
            pass

    def log(self, ip, selector, status, size):
        access_logger.info(f'AS- {ip} - GOPHER {selector!r} - {status} - {size}')


class GopherServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def start_gopher_server():
    if not GOPHER_HOST:
        return
    try:
        server = GopherServer((GOPHER_BIND, GOPHER_PORT), GopherHandler)
    except OSError as e:
        # never take the web side down over this
        app.logger.error(f'Gopher server could not listen on {GOPHER_BIND}:{GOPHER_PORT}: {e}')
        return
    threading.Thread(target=server.serve_forever, name='gopher', daemon=True).start()
    access_logger.info(f'Gopher server on {GOPHER_BIND}:{GOPHER_PORT}, advertised as {GOPHER_HOST}')


if __name__ == '__main__':
    debug = os.environ.get('DEBUG', 'false').lower() == 'true'
    # with the debug reloader, only the child that actually serves should own the port
    if not debug or os.environ.get('WERKZEUG_RUN_MAIN') == 'true':
        start_gopher_server()
    app.run(host='0.0.0.0', port=80, debug=debug)
else:
    # imported by gunicorn: runs once in the single worker
    start_gopher_server()