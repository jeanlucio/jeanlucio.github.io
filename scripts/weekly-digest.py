#!/usr/bin/env python3
# Gera o post "Destaques da Semana" com os plugins novos detectados no Moodle.org.
#
# Modos de uso:
#   weekly-digest.py --preview   (domingo 20h) — gera rascunho, envia prévia no Telegram
#   weekly-digest.py --publish   (segunda 14h) — publica o rascunho se ainda não commitado

import json
import re
import subprocess
import sys
import time
import datetime
import urllib.error
import urllib.request
from pathlib import Path

ENV_FILE     = Path.home() / '.phpcs-ai.env'
WEEKLY_FILE  = Path.home() / '.moodle-plugins-weekly.json'
DRAFT_FILE   = Path.home() / '.moodle-weekly-draft.json'
SITE_REPO    = Path.home() / 'jeanlucio-github-io'
BLOG_DIR     = SITE_REPO / 'src' / 'content' / 'blog'
SOCIAL_DIR   = SITE_REPO / '.github' / 'social'
SITE_URL     = 'https://jeanlucio.github.io'
HERO_IMAGE   = '/images/destaques-semana-capa.jpg'
HERO_ALT     = 'Ilustração dos destaques da semana: computador exibindo um painel de ambiente virtual de aprendizagem, capelo de formatura apoiado no monitor e calendário de mesa estilizado com destaque em estrela'

TOP_N        = 7   # Máximo de plugins destacados no post
SUMMARY_MAX  = 220   # Caracteres do resumo de cada plugin enviados à IA
PROMPT_MAX   = 20000 # Acima disso, os plugins passam por uma pré-seleção em lotes
BATCH_SIZE   = 25    # Plugins por lote na pré-seleção
BATCH_PAUSE  = 20    # Segundos entre chamadas, por causa dos limites por minuto
BATCH_PICKS  = 3     # Finalistas por lote


# ---------------------------------------------------------------------------
# Utilitários
# ---------------------------------------------------------------------------

def load_env() -> dict:
    env: dict = {}
    if not ENV_FILE.exists():
        return env
    for line in ENV_FILE.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith('#') and '=' in line:
            key, _, val = line.partition('=')
            env[key.strip()] = val.strip()
    return env


def week_range() -> tuple[datetime.date, datetime.date]:
    today = datetime.date.today()
    # When running on Monday (publish day), refer to the week that just ended.
    if today.weekday() == 0:
        today -= datetime.timedelta(days=1)
    monday = today - datetime.timedelta(days=today.weekday())
    sunday = monday + datetime.timedelta(days=6)
    return monday, sunday


def format_date_range(monday: datetime.date, sunday: datetime.date) -> str:
    months = [
        '', 'jan', 'fev', 'mar', 'abr', 'mai', 'jun',
        'jul', 'ago', 'set', 'out', 'nov', 'dez',
    ]
    if monday.month == sunday.month:
        return f'{monday.day} a {sunday.day} de {months[sunday.month]}'
    return f'{monday.day} {months[monday.month]} a {sunday.day} {months[sunday.month]}'


def post_slug(pub_date: datetime.date) -> str:
    return f'destaques-semana-{pub_date.strftime("%Y-%m-%d")}'


# ---------------------------------------------------------------------------
# Chamadas de IA
# ---------------------------------------------------------------------------

def http_post(url: str, headers: dict, body: dict) -> dict:
    data = json.dumps(body).encode()
    req = urllib.request.Request(
        url,
        data=data,
        headers={'User-Agent': 'weekly-digest/1.0', **headers, 'Content-Type': 'application/json'},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read())


def call_gemini(prompt: str, key: str) -> str:
    url = (
        'https://generativelanguage.googleapis.com/v1beta/'
        f'models/gemini-flash-latest:generateContent?key={key}'
    )
    body = {'contents': [{'parts': [{'text': prompt}]}]}
    result = http_post(url, {}, body)
    return result['candidates'][0]['content']['parts'][0]['text'].strip()


def call_openai_compat(prompt: str, key: str, api_url: str, model: str) -> str:
    body = {
        'model': model,
        'messages': [{'role': 'user', 'content': prompt}],
        # Reasoning models spend part of this budget thinking; too low a cap truncates the post itself.
        'max_tokens': 16000,
    }
    result = http_post(api_url, {'Authorization': f'Bearer {key}'}, body)
    return result['choices'][0]['message']['content'].strip()


def call_ai(prompt: str, env: dict, validate=None) -> str:
    """Try each provider in turn; a response rejected by `validate` counts as a failure."""
    providers = []
    if env.get('GEMINI_KEY'):
        providers.append(lambda: call_gemini(prompt, env['GEMINI_KEY']))
    if env.get('GROQ_KEY'):
        providers.append(lambda: call_openai_compat(
            prompt, env['GROQ_KEY'],
            'https://api.groq.com/openai/v1/chat/completions',
            env.get('GROQ_MODEL', 'openai/gpt-oss-120b'),
        ))
    if env.get('OPENAI_KEY') and env.get('OPENAI_URL'):
        providers.append(lambda: call_openai_compat(
            prompt, env['OPENAI_KEY'], env['OPENAI_URL'],
            env.get('OPENAI_MODEL', 'deepseek/deepseek-v4-flash'),
        ))
    if env.get('OPENAI2_KEY') and env.get('OPENAI2_URL'):
        providers.append(lambda: call_openai_compat(
            prompt, env['OPENAI2_KEY'], env['OPENAI2_URL'],
            env.get('OPENAI2_MODEL', 'openai/gpt-oss-120b:free'),
        ))
    for fn in providers:
        try:
            result = fn()
            if not result:
                continue
            if validate is not None and not validate(result):
                print(f'  Resposta de IA incompleta ({len(result)} caracteres), tentando o próximo provedor.')
                continue
            return result
        except Exception as exc:
            print(f'  IA falhou: {exc}')
    raise RuntimeError('Todos os provedores de IA falharam.')


# ---------------------------------------------------------------------------
# Avaliação: vale publicar mesmo com poucos plugins?
# ---------------------------------------------------------------------------

def ai_worth_publishing(plugins: list[dict], env: dict) -> tuple[bool, str]:
    plugin_list = '\n'.join(
        f'- {p["name"]} ({p["component"]}): {p["summary"]}'
        for p in plugins
    )
    prompt = (
        f'Há apenas {len(plugins)} plugin(s) novo(s) no Moodle Marketplace esta semana:\n\n'
        f'{plugin_list}\n\n'
        'Como especialista em Moodle, avalie: existe pelo menos um plugin aqui que seja '
        'suficientemente relevante ou inovador para justificar um post de blog para '
        'professores e administradores de Moodle?\n'
        'Responda EXATAMENTE no formato:\n'
        'DECISAO: SIM\n'
        'MOTIVO: <uma frase explicando>\n'
        'ou\n'
        'DECISAO: NAO\n'
        'MOTIVO: <uma frase explicando>'
    )
    try:
        response = call_ai(prompt, env)
        sim = bool(re.search(r'^DECISAO:\s*SIM', response, re.MULTILINE | re.IGNORECASE))
        motivo_match = re.search(r'^MOTIVO:\s*(.+)', response, re.MULTILINE)
        motivo = motivo_match.group(1).strip() if motivo_match else response[:120]
        return sim, motivo
    except Exception as exc:
        return True, f'(avaliação de IA falhou: {exc})'


# ---------------------------------------------------------------------------
# Geração do post
# ---------------------------------------------------------------------------

def price_label(plugin: dict) -> str:
    label = plugin.get('preco', '')
    detail = plugin.get('preco_detalhe', '')
    if label == 'pago':
        return f'pago (a partir de {detail})' if detail else 'pago'
    if label == 'gratuito':
        return 'gratuito'
    return 'preço não identificado'


def short_summary(text: str, limit: int = SUMMARY_MAX) -> str:
    text = ' '.join(text.split())
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(' ', 1)[0].rstrip(' ,;:.') + '…'


def preselect_plugins(plugins: list[dict], env: dict) -> list[dict]:
    """Narrow a long list down in batches so each AI call stays small.

    Returns the original list when it already fits in one prompt. A batch that
    fails keeps all of its plugins, so nothing is silently dropped.
    """
    if len(build_digest_prompt(plugins, '')) <= PROMPT_MAX:
        return plugins
    finalists: list[dict] = []
    for start in range(0, len(plugins), BATCH_SIZE):
        if start:
            time.sleep(BATCH_PAUSE)  # respeita o limite de tokens por minuto dos planos gratuitos
        batch = plugins[start:start + BATCH_SIZE]
        lines = '\n'.join(
            f'- `{p["component"]}` {p["name"]} ({p["tipo"]}): {short_summary(p["summary"])}'
            for p in batch
        )
        prompt = (
            'Você é um educador especialista em Moodle. Dos plugins abaixo, escolha até '
            f'{BATCH_PICKS} mais interessantes para professores, coordenadores e administradores '
            '(pedagogia, produtividade, acessibilidade ou novidade técnica relevante). '
            'Ignore nichos muito específicos ou redundantes com o core.\n'
            'Responda APENAS com os códigos dos componentes escolhidos, um por linha, '
            'exatamente como aparecem entre crases. Sem explicações.\n\n' + lines
        )
        valid = {p['component'] for p in batch}
        try:
            answer = call_ai(prompt, env)
            chosen = [c for c in re.findall(r'[a-z0-9]+_[a-z0-9_]+', answer) if c in valid]
            picked = [p for p in batch if p['component'] in dict.fromkeys(chosen)]
            if not picked:
                raise ValueError('nenhum componente válido na resposta')
            finalists.extend(picked[:BATCH_PICKS])
            print(f'  Lote {start // BATCH_SIZE + 1}: {len(picked[:BATCH_PICKS])} finalista(s)')
        except Exception as exc:
            print(f'  Lote {start // BATCH_SIZE + 1} falhou ({exc}); mantendo todos os plugins do lote.')
            finalists.extend(batch)
    time.sleep(BATCH_PAUSE)
    return finalists


def build_digest_prompt(plugins: list[dict], date_range: str) -> str:
    plugin_list = '\n\n'.join(
        f'{i+1}. **{p["name"]}** (`{p["component"]}`) — {p["tipo"]}\n'
        f'   Preço: {price_label(p)}\n'
        f'   {short_summary(p["summary"])}\n'
        f'   {p["link"]}'
        for i, p in enumerate(plugins)
    )
    n = min(TOP_N, len(plugins))
    return (
        'Você é um educador especialista em Moodle escrevendo para um blog técnico em português brasileiro. '
        f'Abaixo estão {len(plugins)} plugin(s) lançado(s) esta semana no Moodle Marketplace. '
        f'Selecione até {n} que sejam interessantes para professores, coordenadores e administradores de Moodle '
        '(pedagogia, produtividade, acessibilidade ou novidades técnicas relevantes). '
        'Ignore os que sejam muito específicos de nicho, redundantes com o core do Moodle ou sem diferencial claro.\n\n'
        'REGRAS DE LINGUAGEM — siga à risca:\n'
        f'- TITULO: use exatamente o formato "Destaques da semana — novos plugins no Moodle ({date_range})"\n'
        '- Nunca use superlativos ou números no título nem na introdução '
        '(proibido: "essenciais", "melhores", "mais úteis", "7 plugins que vão...")\n'
        '- A introdução deve ser neutra: apenas situe o leitor sobre os lançamentos da semana, sem ranking\n'
        '- A conclusão deve ser simples e neutra, sem prometer transformação ou resultados da instituição\n'
        '- Cada plugin: seção `## [Nome](link)` com 2-3 parágrafos sobre o que faz e para quem é útil\n'
        '- Em cada seção, informe de forma natural se o plugin é gratuito ou pago (quando pago, '
        'cite o valor aproximado se disponível). Use o campo "Preço" fornecido para cada plugin; '
        'se estiver "preço não identificado", não invente — apenas omita a menção a preço nessa seção\n'
        '- Não transforme o preço em julgamento de valor ("caro", "vale a pena"); apenas informe\n\n'
        'Escreva o post com o seguinte formato EXATO, sem markdown extra:\n\n'
        '---INICIO---\n'
        'TITULO: <título do post>\n'
        'DESCRICAO: <uma frase descrevendo os plugins abordados, máximo 160 caracteres, sem superlativos>\n'
        'TAGS: <lista de tags separadas por vírgula>\n'
        'CORPO:\n'
        '<corpo completo em Markdown: introdução neutra de 1-2 linhas, '
        'uma seção `## [Nome do Plugin](link)` para cada plugin selecionado com '
        '2-3 parágrafos sobre o que faz e por que é interessante, '
        'e uma conclusão curta e neutra>\n'
        '---FIM---\n\n'
        f'Plugins da semana de {date_range}:\n\n'
        f'{plugin_list}'
    )


def is_complete_digest(text: str) -> bool:
    """A usable digest has the CORPO marker and at least one plugin section, not just a header."""
    return bool(
        re.search(r'^CORPO:\s*$', text, re.MULTILINE)
        and re.search(r'^## ', text, re.MULTILINE)
    )


def parse_ai_response(text: str, date_range: str) -> dict:
    match = re.search(r'---INICIO---\s*(.*?)\s*---FIM---', text, re.DOTALL)
    block = match.group(1) if match else text

    def extract(label: str) -> str:
        m = re.search(rf'^{label}:\s*(.+)', block, re.MULTILINE)
        return m.group(1).strip() if m else ''

    corpo_match = re.search(r'^CORPO:\s*\n(.*)', block, re.DOTALL | re.MULTILINE)
    corpo = corpo_match.group(1).strip() if corpo_match else block

    return {
        'title': extract('TITULO') or f'Destaques da Semana — {date_range.title()}',
        'description': extract('DESCRICAO') or (
            f'Novos plugins lançados no Moodle Marketplace na semana de {date_range}.'
        ),
        'tags': [t.strip() for t in extract('TAGS').split(',') if t.strip()] or [
            'moodle', 'plugins', 'novidades'
        ],
        'body': corpo,
    }


def write_draft(slug: str, parsed: dict, pub_date: datetime.date) -> Path:
    tags_yaml = ', '.join(parsed['tags'])
    frontmatter = (
        f'---\n'
        f'title: "{parsed["title"]}"\n'
        f'description: "{parsed["description"]}"\n'
        f'pubDate: {pub_date.isoformat()}\n'
        f'heroImage: "{HERO_IMAGE}"\n'
        f'category: moodle\n'
        f'tags: [{tags_yaml}]\n'
        f'---\n\n'
        f'![{HERO_ALT}]({HERO_IMAGE})\n\n'
    )
    path = BLOG_DIR / f'{slug}.md'
    path.write_text(frontmatter + parsed['body'] + '\n', encoding='utf-8')
    return path


# ---------------------------------------------------------------------------
# Textos para redes sociais
# ---------------------------------------------------------------------------
#
# publish-linkedin.mjs / publish-bluesky.mjs usam .github/social/<slug>.txt e
# <slug>.bluesky.txt quando existem; sem eles caem em "título + descrição + link".

LINKEDIN_HASHTAGS = '#Moodle #MoodlePlugins #EdTech #Elearning #Education #LMS'
BLUESKY_HASHTAGS = '#Moodle #EdTech'
BLUESKY_LIMIT = 300


def selected_plugins(body: str, plugins: list[dict]) -> list[dict]:
    """Plugins the AI chose to feature, recovered from the `## [Name](link)` headings of the body."""
    by_component = {p['component']: p for p in plugins}
    selected: list[dict] = []
    for component in re.findall(r'^## \[[^\]]+\]\([^)]*plugin=([a-z0-9_]+)\)', body, re.MULTILINE):
        plugin = by_component.get(component)
        if plugin and plugin not in selected:
            selected.append(plugin)
    return selected


def social_price_line(selected: list[dict]) -> str:
    """Price remark only when every featured plugin has a known price; never guesses."""
    labels = {p.get('preco', '') for p in selected}
    if labels == {'gratuito'}:
        return 'Todos gratuitos.' if len(selected) > 1 else 'Gratuito.'
    paid = [p['name'] for p in selected if p.get('preco') == 'pago']
    if paid and labels <= {'gratuito', 'pago'}:
        if len(paid) == len(selected):
            return 'Pagos.' if len(selected) > 1 else 'Pago.'
        return f'Pagos: {", ".join(paid)}. Os demais são gratuitos.'
    return ''


def build_social_lines_prompt(selected: list[dict]) -> str:
    plugin_list = '\n'.join(f'- {p["name"]}: {p["summary"]}' for p in selected)
    return (
        'Para um post de LinkedIn em português brasileiro, escreva UMA linha curta para cada plugin '
        'Moodle abaixo, na mesma ordem, neste formato exato:\n'
        '<um emoji relacionado ao tema> <Nome do plugin> — <o que faz, em até 70 caracteres>\n\n'
        'Regras: um único emoji por linha, no início; sem superlativos; sem mencionar preço; '
        'sem texto antes ou depois das linhas; sem markdown.\n\n'
        f'Plugins:\n{plugin_list}'
    )


def social_lines(selected: list[dict], env: dict) -> list[str]:
    """One emoji line per plugin; falls back to plain names so the post is never blocked by this step."""
    def valid(text: str) -> bool:
        lines = [ln for ln in text.splitlines() if ln.strip()]
        return len(lines) == len(selected) and all(' — ' in ln for ln in lines)

    try:
        raw = call_ai(build_social_lines_prompt(selected), env, validate=valid)
        return [ln.strip() for ln in raw.splitlines() if ln.strip()]
    except Exception as exc:
        print(f'  Linhas sociais por IA falharam, usando só os nomes: {exc}')
        return [f'📌 {p["name"]}' for p in selected]


def build_linkedin_text(parsed: dict, selected: list[dict], lines: list[str], post_url: str) -> str:
    price = social_price_line(selected)
    closing = f'{price} Os detalhes de cada um estão no post 👇' if price else 'Os detalhes de cada um estão no post 👇'
    return (
        f'📦 {parsed["title"]}\n\n'
        'Lançamentos do Moodle Marketplace que chamaram minha atenção nesta semana:\n\n'
        + '\n'.join(lines)
        + f'\n\n{closing}\n{post_url}\n\n{LINKEDIN_HASHTAGS}\n'
    )


def build_bluesky_text(date_range: str, selected: list[dict], post_url: str) -> str:
    """Plugin names that fit in Bluesky's 300-character cap, dropping from the end and adding "e mais"."""
    price = social_price_line(selected)
    names = [p['name'] for p in selected]
    dropped = False
    while True:
        listed = ', '.join(names) + (' e mais' if dropped else '')
        head = f'📦 Novos plugins no Moodle ({date_range}): {listed}.'
        text = f'{head} {price}'.strip() + f'\n\n{post_url}\n\n{BLUESKY_HASHTAGS}'
        if len(text) <= BLUESKY_LIMIT - 10 or len(names) <= 1:
            return text
        names.pop()
        dropped = True


def write_social(slug: str, parsed: dict, plugins: list[dict], date_range: str, env: dict) -> list[Path]:
    selected = selected_plugins(parsed['body'], plugins)
    if not selected:
        print('Nenhum plugin destacado identificado no corpo; textos sociais não gerados.')
        return []
    post_url = f'{SITE_URL}/blog/{slug}/'
    SOCIAL_DIR.mkdir(parents=True, exist_ok=True)
    linkedin = SOCIAL_DIR / f'{slug}.txt'
    bluesky = SOCIAL_DIR / f'{slug}.bluesky.txt'
    linkedin.write_text(
        build_linkedin_text(parsed, selected, social_lines(selected, env), post_url), encoding='utf-8'
    )
    bluesky.write_text(build_bluesky_text(date_range, selected, post_url) + '\n', encoding='utf-8')
    return [linkedin, bluesky]


# ---------------------------------------------------------------------------
# Telegram
# ---------------------------------------------------------------------------

# Telegram rejects messages over 4096 characters; stay a little under it.
TELEGRAM_LIMIT = 4000


def send_telegram(token: str, chat_id: str, text: str, markdown: bool = True) -> None:
    url = f'https://api.telegram.org/bot{token}/sendMessage'
    body = {
        'chat_id': chat_id,
        'text': text,
        'disable_web_page_preview': True,
    }
    if markdown:
        body['parse_mode'] = 'Markdown'
    http_post(url, {}, body)


def split_message(text: str, limit: int = TELEGRAM_LIMIT) -> list[str]:
    """Split text into chunks of at most `limit` characters, breaking at paragraph, then line boundaries."""
    chunks: list[str] = []
    current = ''
    for paragraph in text.split('\n\n'):
        candidate = f'{current}\n\n{paragraph}' if current else paragraph
        if len(candidate) <= limit:
            current = candidate
            continue
        if current:
            chunks.append(current)
        current = ''
        # A single paragraph longer than the limit: fall back to lines, then to a hard cut.
        for line in paragraph.split('\n'):
            candidate = f'{current}\n{line}' if current else line
            if len(candidate) <= limit:
                current = candidate
                continue
            if current:
                chunks.append(current)
            while len(line) > limit:
                chunks.append(line[:limit])
                line = line[limit:]
            current = line
    if current:
        chunks.append(current)
    return chunks


def send_telegram_long(token: str, chat_id: str, text: str) -> None:
    """Send text in as many messages as needed, retrying a chunk as plain text if Markdown is rejected."""
    for chunk in split_message(text):
        try:
            send_telegram(token, chat_id, chunk)
        except urllib.error.HTTPError as exc:
            if exc.code != 400:
                raise
            # Unbalanced Markdown entities in the post body: deliver it as plain text instead of failing.
            send_telegram(token, chat_id, chunk, markdown=False)


def build_preview_message(
    parsed: dict,
    post_path: Path,
    date_range: str,
    plugin_count: int,
    social_paths: list[Path],
) -> str:
    tags = ', '.join(f'`{t}`' for t in parsed['tags'][:5])
    rel_path = post_path.relative_to(Path.home())
    social = ''.join(
        f'\n📱 `~/{path.relative_to(Path.home())}`\n```\n{path.read_text(encoding="utf-8").strip()}\n```\n'
        for path in social_paths
    )
    return (
        f'📋 *Prévia — Destaques da Semana ({date_range})*\n\n'
        f'*{parsed["title"]}*\n'
        f'_{parsed["description"]}_\n\n'
        f'{parsed["body"]}\n\n'
        f'🏷 {tags}\n'
        f'📦 {plugin_count} plugin(s) detectado(s)\n\n'
        f'📝 Edite se necessário:\n`~/{rel_path}`\n{social}\n'
        f'⏰ Será publicado automaticamente na *segunda-feira às 14h*.\n'
        f'Se já tiver editado e quiser publicar antes, faça o commit manualmente.'
    )


# ---------------------------------------------------------------------------
# Git helpers
# ---------------------------------------------------------------------------

def git_is_tracked(post_path: Path) -> bool:
    result = subprocess.run(
        ['git', 'ls-files', '--error-unmatch',
         str(post_path.relative_to(SITE_REPO))],
        cwd=SITE_REPO,
        capture_output=True,
    )
    return result.returncode == 0


def git_commit_push(post_path: Path, slug: str) -> None:
    rel = str(post_path.relative_to(SITE_REPO))
    # The social texts must land in the same commit as the post: the workflow reads them from the checkout.
    socials = [
        str(path.relative_to(SITE_REPO))
        for path in (SOCIAL_DIR / f'{slug}.txt', SOCIAL_DIR / f'{slug}.bluesky.txt')
        if path.exists()
    ]
    subprocess.run(['git', 'add', rel, *socials], cwd=SITE_REPO, check=True)
    subprocess.run(
        ['git', 'commit', '-m', f'add weekly digest {slug}'],
        cwd=SITE_REPO, check=True,
    )
    # Remote moves on its own (the update-versions GitHub Action commits on a
    # schedule), so rebase onto it before pushing or the push is rejected with
    # "fetch first" and the digest never reaches the blog.
    subprocess.run(['git', 'fetch', 'origin', 'main'], cwd=SITE_REPO, check=True)
    subprocess.run(['git', 'rebase', '--autostash', 'origin/main'], cwd=SITE_REPO, check=True)
    subprocess.run(['git', 'push'], cwd=SITE_REPO, check=True)


# ---------------------------------------------------------------------------
# Modo --preview  (domingo 20h)
# ---------------------------------------------------------------------------

def run_preview() -> None:
    if not WEEKLY_FILE.exists():
        print('Nenhum dado acumulado. Encerrando.')
        return

    plugins: list[dict] = json.loads(WEEKLY_FILE.read_text())

    if not plugins:
        print('Acumulador vazio. Encerrando.')
        return

    env = load_env()
    token = env.get('TELEGRAM_TOKEN', '')
    chat_id = env.get('TELEGRAM_CHAT_ID', '')

    if len(plugins) < 3:
        print(f'Apenas {len(plugins)} plugin(s) — consultando IA sobre relevância...')
        worth, motivo = ai_worth_publishing(plugins, env)
        print(f'  Decisão: {"SIM" if worth else "NÃO"} — {motivo}')
        if not worth:
            msg = (
                f'📭 *Destaques da Semana — sem post esta semana*\n\n'
                f'Apenas {len(plugins)} plugin(s) novo(s) e a IA avaliou que não '
                f'justifica publicação.\n_{motivo}_'
            )
            if token and chat_id:
                send_telegram(token, chat_id, msg)
            print('Encerrando sem publicar.')
            return

    monday, sunday = week_range()
    date_range = format_date_range(monday, sunday)
    publish_date = sunday + datetime.timedelta(days=1)
    slug = post_slug(publish_date)
    post_path = BLOG_DIR / f'{slug}.md'

    if post_path.exists():
        print(f'Rascunho já existe: {post_path.name}. Encerrando.')
        return

    print(f'Gerando digest da semana de {date_range} com {len(plugins)} plugin(s)...')
    try:
        candidates = preselect_plugins(plugins, env)
        if len(candidates) != len(plugins):
            print(f'Pré-seleção: {len(plugins)} -> {len(candidates)} plugin(s).')
        raw = call_ai(build_digest_prompt(candidates, date_range), env, validate=is_complete_digest)
    except Exception as exc:
        print(f'Falha ao gerar digest: {exc}')
        if token and chat_id:
            send_telegram(
                token, chat_id,
                f'❌ *Falha ao gerar a prévia do digest semanal*\n\n'
                f'Semana de {date_range}, {len(plugins)} plugin(s) no acumulador.\n\n'
                f'Todos os provedores de IA falharam (`{exc}`). O acumulador não '
                f'foi limpo — rode `weekly-digest.py --preview` de novo depois de '
                f'corrigir, ou gere o post manualmente.',
            )
        sys.exit(1)
    parsed = parse_ai_response(raw, date_range)

    post_path = write_draft(slug, parsed, publish_date)
    print(f'Rascunho criado: {post_path}')
    social_paths = write_social(slug, parsed, plugins, date_range, env)
    for path in social_paths:
        print(f'Texto social criado: {path.name}')

    DRAFT_FILE.write_text(json.dumps({
        'slug': slug,
        'path': str(post_path),
        'created_at': datetime.datetime.now().isoformat(timespec='seconds'),
    }, ensure_ascii=False))

    if token and chat_id:
        msg = build_preview_message(parsed, post_path, date_range, len(plugins), social_paths)
        send_telegram_long(token, chat_id, msg)
        print('Prévia enviada via Telegram.')

    WEEKLY_FILE.write_text('[]', encoding='utf-8')
    print('Acumulador limpo. Post será publicado na segunda às 14h.')


# ---------------------------------------------------------------------------
# Modo --publish  (segunda 14h)
# ---------------------------------------------------------------------------

def run_publish() -> None:
    if not DRAFT_FILE.exists():
        print('Nenhum rascunho pendente. Encerrando.')
        return

    draft = json.loads(DRAFT_FILE.read_text())
    slug = draft['slug']
    post_path = Path(draft['path'])

    env = load_env()
    token = env.get('TELEGRAM_TOKEN', '')
    chat_id = env.get('TELEGRAM_CHAT_ID', '')

    if not post_path.exists():
        print(f'Arquivo removido manualmente: {post_path}')
        DRAFT_FILE.unlink()
        return

    if git_is_tracked(post_path):
        print(f'Post {slug} já foi commitado manualmente. Nada a fazer.')
        DRAFT_FILE.unlink()
        return

    # Never push a draft that is only a header: publishing also triggers LinkedIn/Bluesky posts.
    body = post_path.read_text(encoding='utf-8').split('---', 2)[-1]
    if '---INICIO---' in body or not re.search(r'^## ', body, re.MULTILINE):
        print(f'Rascunho {slug} sem conteúdo. Publicação cancelada.')
        if token and chat_id:
            send_telegram(
                token, chat_id,
                f'❌ *Digest não publicado*\n\n`{slug}` está sem seções de plugins. '
                f'Corrija `{post_path}` e rode `weekly-digest.py --publish`.',
            )
        sys.exit(1)

    print(f'Publicando rascunho: {slug}')
    try:
        git_commit_push(post_path, slug)
    except subprocess.CalledProcessError as exc:
        print(f'Falha ao commitar/publicar: {exc}')
        if token and chat_id:
            send_telegram(
                token, chat_id,
                f'❌ *Falha ao publicar o digest*\n\n`{slug}`\n\n'
                f'O commit/push falhou (`{exc}`). O rascunho continua '
                f'pendente — rode `weekly-digest.py --publish` de novo ou '
                f'publique manualmente.',
            )
        sys.exit(1)
    print('Commit e push realizados.')

    if token and chat_id:
        send_telegram(
            token, chat_id,
            f'✅ *Post publicado automaticamente*\n\n`{slug}`\n\n'
            f'Disponível no site em alguns minutos.',
        )

    DRAFT_FILE.unlink()
    print('Concluído.')


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    mode = sys.argv[1] if len(sys.argv) > 1 else '--preview'
    if mode == '--publish':
        run_publish()
    elif mode == '--preview':
        run_preview()
    else:
        print(f'Modo inválido: {mode}. Use --preview ou --publish.')
        sys.exit(1)


if __name__ == '__main__':
    main()
