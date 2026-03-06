import discord
from discord.ext import commands, tasks
import json, os, asyncio, random, string, datetime, aiohttp, io
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

# ═══════════════════════════════════════════════════════
#  CONFIG
# ═══════════════════════════════════════════════════════
TOKEN    = os.environ.get("TOKEN", "TON_TOKEN_ICI")
PREFIX   = "!"
OWNER_ID = 1220240949574107170

DATA_DIR = "data"
os.makedirs(DATA_DIR, exist_ok=True)

# ═══════════════════════════════════════════════════════
#  SETUP
# ═══════════════════════════════════════════════════════
intents = discord.Intents.all()
bot = commands.Bot(command_prefix=PREFIX, intents=intents, help_command=None)
join_tracker  = {}
vocal_sessions = {}

# ═══════════════════════════════════════════════════════
#  DATA HELPERS
# ═══════════════════════════════════════════════════════
def load(f):
    p = f"{DATA_DIR}/{f}.json"
    if os.path.exists(p):
        with open(p) as fp: return json.load(fp)
    return {}

def save(f, d):
    with open(f"{DATA_DIR}/{f}.json", "w") as fp: json.dump(d, fp, indent=2)

def get_cfg(gid): return load("config").get(str(gid), {})

def set_cfg(gid, key, val):
    cfg = load("config"); cfg.setdefault(str(gid), {})[key] = val; save("config", cfg)

# ═══════════════════════════════════════════════════════
#  PERSONNALISATION PAR SERVEUR
# ═══════════════════════════════════════════════════════
def bot_name(gid):    return get_cfg(gid).get("bot_name", bot.user.name if bot.user else "Bot")
def bot_avatar(gid):  return get_cfg(gid).get("bot_avatar", None)
def get_color(gid):
    c = get_cfg(gid).get("embed_color", "3498db")
    try: return int(c, 16)
    except: return 0x3498db

def make_embed(gid, title="", description="", color=None):
    """Crée un embed avec le nom/avatar/couleur personnalisés du serveur."""
    cfg = get_cfg(gid)
    e = discord.Embed(title=title, description=description, color=color or get_color(gid))
    name   = cfg.get("bot_name", bot.user.name if bot.user else "Bot")
    avatar = cfg.get("bot_avatar", bot.user.display_avatar.url if bot.user else None)
    banniere = cfg.get("banniere_url")
    if banniere: e.set_image(url=banniere)
    e.set_footer(text=name, icon_url=avatar)
    return e

# ═══════════════════════════════════════════════════════
#  LICENCE SYSTEM
# ═══════════════════════════════════════════════════════
def gen_key():
    return '-'.join([''.join(random.choices(string.ascii_uppercase+string.digits, k=5)) for _ in range(4)])

def is_licensed(gid):
    e = load("licenses").get(str(gid)); return e is not None and e.get("active", False)

def guild_owner_id(gid): return load("licenses").get(str(gid), {}).get("owner_id")

def is_guild_owner(ctx): return ctx.author.id == guild_owner_id(ctx.guild.id) or ctx.author.id == OWNER_ID

async def check_lic(ctx):
    if ctx.author.id == OWNER_ID: return True
    if not is_licensed(ctx.guild.id):
        e = make_embed(ctx.guild.id, "🔒 Bot non activé",
            f"Contacte le développeur pour une licence.\n`{PREFIX}activer <clé>`", color=0xe74c3c)
        await ctx.send(embed=e); return False
    return True

# ═══════════════════════════════════════════════════════
#  EVENTS
# ═══════════════════════════════════════════════════════
@bot.event
async def on_ready():
    print(f"✅ {bot.user} | {len(bot.guilds)} serveurs")
    await bot.change_presence(activity=discord.Game(name=f"{PREFIX}aide | Bot ULTIME"))
    check_reminders.start()

@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.MissingPermissions): await ctx.send("🚫 Permission manquante.")
    elif isinstance(error, commands.MemberNotFound): await ctx.send("❌ Membre introuvable.")
    elif isinstance(error, commands.BadArgument): await ctx.send("❌ Argument invalide.")
    elif isinstance(error, commands.CommandNotFound): pass
    else: print(f"ERR: {error}")

async def log_action(guild, msg):
    lid = get_cfg(guild.id).get("logs_channel")
    if lid:
        ch = guild.get_channel(int(lid))
        if ch:
            e = make_embed(guild.id, description=msg, color=0xe67e22)
            e.timestamp = datetime.datetime.utcnow()
            await ch.send(embed=e)

# ═══════════════════════════════════════════════════════
#  LICENCE COMMANDS
# ═══════════════════════════════════════════════════════
@bot.command()
async def genkey(ctx, membre: discord.Member = None):
    if ctx.author.id != OWNER_ID: return await ctx.send("🚫 Accès refusé.")
    key = gen_key()
    keys = load("pending_keys")
    keys[key] = {"used": False, "for": str(membre.id) if membre else None}
    save("pending_keys", keys)
    e = discord.Embed(title="🔑 Clé de licence", color=0xf1c40f)
    e.add_field(name="🗝️ Clé", value=f"```{key}```", inline=False)
    e.add_field(name="📋 Activation", value=f"```{PREFIX}activer {key}```", inline=False)
    e.set_footer(text="Usage unique — Ne pas partager !")
    if membre:
        try: await membre.send(embed=e); await ctx.send(f"✅ Clé envoyée en MP à {membre.mention} !")
        except: await ctx.send(f"✅ Clé : `{key}`\n⚠️ MP fermés pour {membre.mention}.")
    else: await ctx.send(embed=e)

@bot.command()
async def activer(ctx, key: str):
    if not ctx.author.guild_permissions.administrator: return await ctx.send("🚫 Admin requis.")
    keys = load("pending_keys"); lics = load("licenses")
    if key not in keys: return await ctx.send("❌ Clé invalide.")
    if keys[key].get("used"): return await ctx.send("❌ Clé déjà utilisée.")
    if is_licensed(ctx.guild.id): return await ctx.send("✅ Déjà activé !")
    keys[key]["used"] = True; save("pending_keys", keys)
    lics[str(ctx.guild.id)] = {"active": True, "owner_id": ctx.author.id, "key": key}
    save("licenses", lics)
    e = discord.Embed(title="✅ Bot Activé !", description=f"**{ctx.guild.name}** est maintenant premium ! 🎉\nTape `{PREFIX}aide` pour commencer.\nPersonnalise avec `{PREFIX}setname`, `{PREFIX}setavatar`, etc.", color=0x2ecc71)
    await ctx.send(embed=e)
    try:
        owner = await bot.fetch_user(OWNER_ID)
        await owner.send(f"🔑 **{ctx.guild.name}** activé par **{ctx.author}** | Clé : `{key}`")
    except: pass

@bot.command()
async def revokekey(ctx, guild_id: int):
    if ctx.author.id != OWNER_ID: return await ctx.send("🚫 Accès refusé.")
    lics = load("licenses")
    if str(guild_id) not in lics: return await ctx.send("❌ Introuvable.")
    lics[str(guild_id)]["active"] = False; save("licenses", lics)
    await ctx.send(f"✅ Licence révoquée.")

@bot.command()
async def listlicenses(ctx):
    if ctx.author.id != OWNER_ID: return await ctx.send("🚫 Accès refusé.")
    lics = load("licenses")
    if not lics: return await ctx.send("📭 Aucune licence.")
    e = discord.Embed(title="📋 Licences actives", color=0x3498db); desc = ""
    for gid, info in lics.items():
        g = bot.get_guild(int(gid)); nom = g.name if g else gid
        desc += f"{'✅' if info.get('active') else '❌'} **{nom}** — <@{info.get('owner_id')}>\n"
    e.description = desc; await ctx.send(embed=e)

# ═══════════════════════════════════════════════════════
#  PERSONNALISATION PAR SERVEUR (OWNER DU SERV)
# ═══════════════════════════════════════════════════════
@bot.command()
async def setname(ctx, *, nom: str):
    """Change le nom affiché du bot sur CE serveur uniquement."""
    if not await check_lic(ctx): return
    if not is_guild_owner(ctx): return await ctx.send("🚫 Owner uniquement.")
    set_cfg(ctx.guild.id, "bot_name", nom)
    await ctx.send(f"✅ Nom du bot sur ce serveur → **{nom}**\n*(Visible dans tous les embeds et messages du bot)*")

@bot.command()
async def setavatar(ctx, url: str = None):
    """Change l'avatar affiché du bot sur CE serveur uniquement."""
    if not await check_lic(ctx): return
    if not is_guild_owner(ctx): return await ctx.send("🚫 Owner uniquement.")
    url = url or (ctx.message.attachments[0].url if ctx.message.attachments else None)
    if not url: return await ctx.send("❌ URL ou pièce jointe requise.")
    set_cfg(ctx.guild.id, "bot_avatar", url)
    e = make_embed(ctx.guild.id, "✅ Avatar mis à jour !", "L'avatar apparaîtra dans tous les embeds du bot sur ce serveur.")
    e.set_thumbnail(url=url)
    await ctx.send(embed=e)

@bot.command()
async def setstatus(ctx, type_s: str, *, texte: str):
    if not await check_lic(ctx): return
    if not is_guild_owner(ctx): return await ctx.send("🚫 Owner uniquement.")
    types = {"joue": discord.ActivityType.playing, "regarde": discord.ActivityType.watching,
             "ecoute": discord.ActivityType.listening, "stream": discord.ActivityType.streaming}
    if type_s not in types: return await ctx.send("❌ Types : joue, regarde, ecoute, stream")
    await bot.change_presence(activity=discord.Activity(type=types[type_s], name=texte))
    await ctx.send(f"✅ Statut → {type_s} **{texte}**")

@bot.command()
async def setbanniere(ctx, url: str = None):
    if not await check_lic(ctx): return
    if not is_guild_owner(ctx): return await ctx.send("🚫 Owner uniquement.")
    url = url or (ctx.message.attachments[0].url if ctx.message.attachments else None)
    if not url: return await ctx.send("❌ URL requise.")
    set_cfg(ctx.guild.id, "banniere_url", url)
    e = make_embed(ctx.guild.id, "🖼️ Bannière mise à jour !"); e.set_image(url=url)
    await ctx.send(embed=e)

@bot.command()
async def setprefix(ctx, p: str):
    if not await check_lic(ctx): return
    if not is_guild_owner(ctx): return await ctx.send("🚫 Owner uniquement.")
    set_cfg(ctx.guild.id, "prefix", p); await ctx.send(f"✅ Préfixe → **{p}**")

@bot.command()
async def setcouleur(ctx, couleur: str):
    if not await check_lic(ctx): return
    if not is_guild_owner(ctx): return await ctx.send("🚫 Owner uniquement.")
    try: int(couleur.replace("#",""), 16)
    except: return await ctx.send("❌ Ex: `#FF5733`")
    set_cfg(ctx.guild.id, "embed_color", couleur.replace("#",""))
    e = make_embed(ctx.guild.id, "✅ Couleur mise à jour !", f"Nouvelle couleur : `{couleur}`", color=int(couleur.replace("#",""), 16))
    await ctx.send(embed=e)

@bot.command()
async def botprofil(ctx):
    """Affiche le profil personnalisé du bot sur ce serveur."""
    if not await check_lic(ctx): return
    cfg = get_cfg(ctx.guild.id)
    e = make_embed(ctx.guild.id, f"🤖 Profil de {bot_name(ctx.guild.id)}")
    e.add_field(name="📛 Nom", value=cfg.get("bot_name", bot.user.name), inline=True)
    e.add_field(name="🎨 Couleur", value=f"`#{cfg.get('embed_color', '3498db')}`", inline=True)
    e.add_field(name="🖼️ Avatar perso", value="✅ Oui" if cfg.get("bot_avatar") else "❌ Non", inline=True)
    e.add_field(name="🖼️ Bannière", value="✅ Oui" if cfg.get("banniere_url") else "❌ Non", inline=True)
    if cfg.get("bot_avatar"): e.set_thumbnail(url=cfg["bot_avatar"])
    await ctx.send(embed=e)

# ═══════════════════════════════════════════════════════
#  COMMANDES PERSONNALISÉES
# ═══════════════════════════════════════════════════════
@bot.command()
async def commande(ctx, action: str, nom: str = None, *, reponse: str = None):
    """Crée/supprime des commandes personnalisées. !commande add <nom> <réponse>"""
    if not await check_lic(ctx): return
    if not ctx.author.guild_permissions.manage_messages: return await ctx.send("🚫 Permission manquante.")
    cmds = load("custom_commands"); gid = str(ctx.guild.id)
    if gid not in cmds: cmds[gid] = {}
    if action == "add":
        if not nom or not reponse: return await ctx.send("❌ Usage : `!commande add <nom> <réponse>`")
        cmds[gid][nom] = reponse; save("custom_commands", cmds)
        await ctx.send(f"✅ Commande `!{nom}` créée !")
    elif action == "del":
        if nom in cmds[gid]: del cmds[gid][nom]; save("custom_commands", cmds); await ctx.send(f"✅ Commande `!{nom}` supprimée.")
        else: await ctx.send("❌ Commande introuvable.")
    elif action == "list":
        if not cmds[gid]: return await ctx.send("📭 Aucune commande personnalisée.")
        e = make_embed(ctx.guild.id, "📋 Commandes personnalisées", "\n".join([f"`!{k}` → {v[:50]}" for k,v in cmds[gid].items()]))
        await ctx.send(embed=e)

# ═══════════════════════════════════════════════════════
#  AIDE
# ═══════════════════════════════════════════════════════
@bot.command()
async def aide(ctx):
    if not await check_lic(ctx): return
    e = make_embed(ctx.guild.id, f"📖 {bot_name(ctx.guild.id)} — Aide complète")
    e.add_field(name="🔨 Modération", value="`kick` `ban` `unban` `mute` `unmute` `warn` `warnings` `clearwarns` `clear` `lock` `unlock` `slowmode`", inline=False)
    e.add_field(name="💰 Économie", value="`solde` `daily` `travail` `vol` `pay` `deposer` `retirer` `shop` `acheter` `inventaire` `richesse`", inline=False)
    e.add_field(name="🎮 Jeux", value="`coinflip` `des` `blackjack` `roulette` `pfc` `devinette` `pendu`", inline=False)
    e.add_field(name="⭐ Niveaux XP", value="`rank` `topxp` `setlevelrole`", inline=False)
    e.add_field(name="🏆 Fame & Duels", value="`duel` `resultatduel` `nomine` `topfame` `mafame`", inline=False)
    e.add_field(name="📊 Stats", value="`stats` `topstats` `graphvocal`", inline=False)
    e.add_field(name="🎉 Giveaway", value="`gcreate` `gend` `greroll`", inline=False)
    e.add_field(name="📣 Sondages", value="`sondage` `vote`", inline=False)
    e.add_field(name="🎟️ Tickets", value="`setticket` `closeticket`", inline=False)
    e.add_field(name="🛡️ Sécurité", value="`antiraid` `antispam`", inline=False)
    e.add_field(name="👋 Bienvenue", value="`setwelcome` `setbye`", inline=False)
    e.add_field(name="🎨 Personnalisation", value="`setname` `setavatar` `setstatus` `setbanniere` `setprefix` `setcouleur` `botprofil`", inline=False)
    e.add_field(name="🌍 Divers", value="`meteo` `blague` `userinfo` `serverinfo` `ping` `rappel` `commande`", inline=False)
    await ctx.send(embed=e)

@bot.command()
async def ping(ctx):
    if not await check_lic(ctx): return
    await ctx.send(f"🏓 Pong ! `{round(bot.latency*1000)}ms`")

@bot.command()
async def userinfo(ctx, m: discord.Member = None):
    if not await check_lic(ctx): return
    m = m or ctx.author
    roles = [r.mention for r in m.roles if r.name != "@everyone"]
    e = make_embed(ctx.guild.id, f"👤 {m.display_name}")
    e.set_thumbnail(url=m.display_avatar.url)
    e.add_field(name="🆔 ID", value=m.id, inline=True)
    e.add_field(name="📅 Rejoint", value=m.joined_at.strftime("%d/%m/%Y") if m.joined_at else "?", inline=True)
    e.add_field(name="🎂 Créé", value=m.created_at.strftime("%d/%m/%Y"), inline=True)
    e.add_field(name=f"🎭 Rôles ({len(roles)})", value=", ".join(roles) if roles else "Aucun", inline=False)
    await ctx.send(embed=e)

@bot.command()
async def serverinfo(ctx):
    if not await check_lic(ctx): return
    g = ctx.guild
    e = make_embed(ctx.guild.id, f"🌐 {g.name}")
    if g.icon: e.set_thumbnail(url=g.icon.url)
    e.add_field(name="👑 Owner", value=g.owner.mention, inline=True)
    e.add_field(name="👥 Membres", value=g.member_count, inline=True)
    e.add_field(name="💬 Salons", value=len(g.channels), inline=True)
    e.add_field(name="🎭 Rôles", value=len(g.roles), inline=True)
    e.add_field(name="📅 Créé", value=g.created_at.strftime("%d/%m/%Y"), inline=True)
    await ctx.send(embed=e)

# ═══════════════════════════════════════════════════════
#  MODÉRATION
# ═══════════════════════════════════════════════════════
@bot.command()
@commands.has_permissions(kick_members=True)
async def kick(ctx, m: discord.Member, *, r="Aucune raison"):
    if not await check_lic(ctx): return
    await m.kick(reason=r); await ctx.send(f"👢 **{m}** kické. | {r}")
    await log_action(ctx.guild, f"👢 **Kick** | {m} par {ctx.author} | {r}")

@bot.command()
@commands.has_permissions(ban_members=True)
async def ban(ctx, m: discord.Member, *, r="Aucune raison"):
    if not await check_lic(ctx): return
    await m.ban(reason=r); await ctx.send(f"🔨 **{m}** banni. | {r}")
    await log_action(ctx.guild, f"🔨 **Ban** | {m} par {ctx.author} | {r}")

@bot.command()
@commands.has_permissions(ban_members=True)
async def unban(ctx, *, user: str):
    if not await check_lic(ctx): return
    banned = [b async for b in ctx.guild.bans()]
    for b in banned:
        if str(b.user) == user or str(b.user.id) == user:
            await ctx.guild.unban(b.user); return await ctx.send(f"✅ **{b.user}** débanni.")
    await ctx.send("❌ Introuvable.")

@bot.command()
@commands.has_permissions(moderate_members=True)
async def mute(ctx, m: discord.Member, duree: int = 10, *, r="Aucune raison"):
    if not await check_lic(ctx): return
    until = discord.utils.utcnow() + datetime.timedelta(minutes=duree)
    await m.timeout(until, reason=r)
    await ctx.send(f"🔇 **{m}** mute {duree}min. | {r}")
    await log_action(ctx.guild, f"🔇 **Mute** | {m} par {ctx.author} | {duree}min | {r}")

@bot.command()
@commands.has_permissions(moderate_members=True)
async def unmute(ctx, m: discord.Member):
    if not await check_lic(ctx): return
    await m.timeout(None); await ctx.send(f"🔊 **{m}** unmute.")

@bot.command()
@commands.has_permissions(manage_messages=True)
async def warn(ctx, m: discord.Member, *, r="Aucune raison"):
    if not await check_lic(ctx): return
    warns = load("warns"); gid, uid = str(ctx.guild.id), str(m.id)
    if gid not in warns: warns[gid] = {}
    if uid not in warns[gid]: warns[gid][uid] = []
    warns[gid][uid].append({"raison": r, "par": str(ctx.author), "date": datetime.datetime.utcnow().isoformat()})
    save("warns", warns)
    total = len(warns[gid][uid])
    await ctx.send(f"⚠️ **{m}** averti. (`{total}` warn(s)) | {r}")
    await log_action(ctx.guild, f"⚠️ **Warn** | {m} | {r} | Total: {total}")

@bot.command()
async def warnings(ctx, m: discord.Member = None):
    if not await check_lic(ctx): return
    m = m or ctx.author
    ws = load("warns").get(str(ctx.guild.id), {}).get(str(m.id), [])
    if not ws: return await ctx.send(f"✅ **{m}** n'a aucun warn.")
    e = make_embed(ctx.guild.id, f"⚠️ Warns de {m.display_name}")
    for i, w in enumerate(ws, 1): e.add_field(name=f"Warn #{i}", value=f"{w['raison']} — par {w['par']}", inline=False)
    await ctx.send(embed=e)

@bot.command()
@commands.has_permissions(manage_messages=True)
async def clearwarns(ctx, m: discord.Member):
    if not await check_lic(ctx): return
    warns = load("warns"); gid = str(ctx.guild.id)
    if gid in warns: warns[gid][str(m.id)] = []
    save("warns", warns); await ctx.send(f"✅ Warns de **{m}** effacés.")

@bot.command()
@commands.has_permissions(manage_messages=True)
async def clear(ctx, n: int = 5):
    if not await check_lic(ctx): return
    await ctx.channel.purge(limit=n+1)
    msg = await ctx.send(f"🗑️ **{n}** message(s) supprimé(s).")
    await msg.delete(delay=3)

@bot.command()
@commands.has_permissions(manage_channels=True)
async def lock(ctx):
    if not await check_lic(ctx): return
    await ctx.channel.set_permissions(ctx.guild.default_role, send_messages=False)
    await ctx.send("🔒 Salon verrouillé !")

@bot.command()
@commands.has_permissions(manage_channels=True)
async def unlock(ctx):
    if not await check_lic(ctx): return
    await ctx.channel.set_permissions(ctx.guild.default_role, send_messages=True)
    await ctx.send("🔓 Salon déverrouillé !")

@bot.command()
@commands.has_permissions(manage_channels=True)
async def slowmode(ctx, secondes: int = 0):
    if not await check_lic(ctx): return
    await ctx.channel.edit(slowmode_delay=secondes)
    await ctx.send(f"🐌 Slowmode → **{secondes}s**" if secondes else "✅ Slowmode désactivé.")

@bot.command()
@commands.has_permissions(administrator=True)
async def setlogs(ctx, channel: discord.TextChannel):
    if not await check_lic(ctx): return
    set_cfg(ctx.guild.id, "logs_channel", str(channel.id))
    await ctx.send(f"✅ Logs → {channel.mention}")

# ═══════════════════════════════════════════════════════
#  LOGS AUTO
# ═══════════════════════════════════════════════════════
@bot.event
async def on_message_delete(message):
    if message.author.bot or not message.guild: return
    if not is_licensed(message.guild.id): return
    await log_action(message.guild, f"🗑️ **Supprimé** par **{message.author}** dans {message.channel.mention} :\n`{message.content[:400]}`")

@bot.event
async def on_message_edit(before, after):
    if before.author.bot or not before.guild: return
    if not is_licensed(before.guild.id): return
    if before.content == after.content: return
    await log_action(before.guild, f"✏️ **Modifié** par **{before.author}**\nAvant: `{before.content[:200]}`\nAprès: `{after.content[:200]}`")

@bot.event
async def on_member_ban(guild, user):
    if not is_licensed(guild.id): return
    await log_action(guild, f"🔨 **{user}** banni.")

@bot.event
async def on_member_unban(guild, user):
    if not is_licensed(guild.id): return
    await log_action(guild, f"✅ **{user}** débanni.")

# ═══════════════════════════════════════════════════════
#  BIENVENUE / AU REVOIR
# ═══════════════════════════════════════════════════════
@bot.command()
@commands.has_permissions(administrator=True)
async def setwelcome(ctx, channel: discord.TextChannel, *, message: str = None):
    if not await check_lic(ctx): return
    cfg = load("config"); gid = str(ctx.guild.id)
    cfg.setdefault(gid, {})["welcome_channel"] = str(channel.id)
    if message: cfg[gid]["welcome_message"] = message
    save("config", cfg)
    await ctx.send(f"✅ Bienvenue → {channel.mention}\nVariables : `{{user}}` `{{server}}` `{{count}}`")

@bot.command()
@commands.has_permissions(administrator=True)
async def setbye(ctx, channel: discord.TextChannel):
    if not await check_lic(ctx): return
    set_cfg(ctx.guild.id, "bye_channel", str(channel.id))
    await ctx.send(f"✅ Au revoir → {channel.mention}")

@bot.event
async def on_member_join(member):
    if not is_licensed(member.guild.id): return
    cfg = get_cfg(member.guild.id)

    # Anti-raid
    if cfg.get("antiraid"):
        gid = member.guild.id
        now = datetime.datetime.utcnow()
        if gid not in join_tracker: join_tracker[gid] = []
        join_tracker[gid] = [t for t in join_tracker[gid] if (now-t).seconds < 10]
        join_tracker[gid].append(now)
        if len(join_tracker[gid]) >= 5:
            await member.kick(reason="Anti-raid")
            await log_action(member.guild, f"🛡️ **Anti-raid** : {member} kické.")
            return

    # Bienvenue
    wc = cfg.get("welcome_channel")
    if wc:
        ch = member.guild.get_channel(int(wc))
        if ch:
            msg = cfg.get("welcome_message", f"Bienvenue sur **{member.guild.name}**, {{user}} ! 🎉")
            msg = msg.replace("{user}", member.mention).replace("{server}", member.guild.name).replace("{count}", str(member.guild.member_count))
            e = make_embed(member.guild.id, "👋 Nouveau membre !", msg, color=0x2ecc71)
            e.set_thumbnail(url=member.display_avatar.url)
            e.set_footer(text=f"Membre #{member.guild.member_count}")
            await ch.send(embed=e)

@bot.event
async def on_member_remove(member):
    if not is_licensed(member.guild.id): return
    cfg = get_cfg(member.guild.id)
    bye = cfg.get("bye_channel")
    if bye:
        ch = member.guild.get_channel(int(bye))
        if ch:
            e = make_embed(member.guild.id, description=f"👋 **{member.display_name}** a quitté le serveur.", color=0xe74c3c)
            await ch.send(embed=e)
    await log_action(member.guild, f"👋 **{member}** a quitté.")

# ═══════════════════════════════════════════════════════
#  NIVEAUX XP
# ═══════════════════════════════════════════════════════
def xp_needed(lvl): return 100*(lvl**2)+50*lvl+100

@bot.event
async def on_message(message):
    if message.author.bot or not message.guild: return

    # Commandes perso
    if is_licensed(message.guild.id):
        cmds = load("custom_commands").get(str(message.guild.id), {})
        content = message.content.lstrip(PREFIX)
        if content in cmds:
            await message.channel.send(cmds[content]); return

    if is_licensed(message.guild.id):
        xp_data = load("xp"); gid, uid = str(message.guild.id), str(message.author.id)
        if gid not in xp_data: xp_data[gid] = {}
        if uid not in xp_data[gid]: xp_data[gid][uid] = {"xp": 0, "level": 1}
        xp_data[gid][uid]["xp"] += random.randint(5, 15)
        lvl = xp_data[gid][uid]["level"]
        if xp_data[gid][uid]["xp"] >= xp_needed(lvl):
            xp_data[gid][uid]["level"] += 1; xp_data[gid][uid]["xp"] = 0
            new_lvl = xp_data[gid][uid]["level"]; save("xp", xp_data)
            e = make_embed(message.guild.id, "⬆️ Level Up !", f"GG {message.author.mention} ! Niveau **{new_lvl}** ! 🎉", color=0xf1c40f)
            await message.channel.send(embed=e)
            cfg = load("config"); lr = cfg.get(gid, {}).get("level_roles", {})
            if str(new_lvl) in lr:
                role = message.guild.get_role(int(lr[str(new_lvl)]))
                if role: await message.author.add_roles(role); await message.channel.send(f"🎭 {message.author.mention} → rôle **{role.name}** !")
        else: save("xp", xp_data)

    await bot.process_commands(message)

@bot.command()
async def rank(ctx, m: discord.Member = None):
    if not await check_lic(ctx): return
    m = m or ctx.author
    d = load("xp").get(str(ctx.guild.id), {}).get(str(m.id), {"xp": 0, "level": 1})
    lvl, xp = d["level"], d["xp"]; needed = xp_needed(lvl)
    bar = "█"*int((xp/needed)*20) + "░"*(20-int((xp/needed)*20))
    e = make_embed(ctx.guild.id, f"⭐ Rang de {m.display_name}")
    e.set_thumbnail(url=m.display_avatar.url)
    e.add_field(name="🏆 Niveau", value=str(lvl), inline=True)
    e.add_field(name="⭐ XP", value=f"{xp}/{needed}", inline=True)
    e.add_field(name="📊 Progression", value=f"`{bar}`", inline=False)
    await ctx.send(embed=e)

@bot.command()
async def topxp(ctx):
    if not await check_lic(ctx): return
    data = load("xp").get(str(ctx.guild.id), {})
    if not data: return await ctx.send("📭 Aucune donnée.")
    top = sorted(data.items(), key=lambda x: (x[1]["level"], x[1]["xp"]), reverse=True)[:10]
    medailles = ["🥇","🥈","🥉"]+["🔹"]*7
    e = make_embed(ctx.guild.id, "🏆 Top XP"); desc = ""
    for i,(uid,d) in enumerate(top):
        mm = ctx.guild.get_member(int(uid)); nom = mm.display_name if mm else "Inconnu"
        desc += f"{medailles[i]} **{nom}** — Niv `{d['level']}` | XP `{d['xp']}`\n"
    e.description = desc; await ctx.send(embed=e)

@bot.command()
@commands.has_permissions(administrator=True)
async def setlevelrole(ctx, level: int, role: discord.Role):
    if not await check_lic(ctx): return
    cfg = load("config"); gid = str(ctx.guild.id)
    cfg.setdefault(gid, {}).setdefault("level_roles", {})[str(level)] = str(role.id)
    save("config", cfg); await ctx.send(f"✅ Niveau **{level}** → rôle **{role.name}**")

# ═══════════════════════════════════════════════════════
#  STATS VOCALES + MESSAGES + GRAPHIQUE
# ═══════════════════════════════════════════════════════
@bot.event
async def on_voice_state_update(member, before, after):
    if member.bot or not member.guild: return
    uid = str(member.id)
    if before.channel is None and after.channel is not None:
        vocal_sessions[uid] = datetime.datetime.utcnow()
    elif before.channel is not None and after.channel is None:
        if uid in vocal_sessions:
            mins = (datetime.datetime.utcnow() - vocal_sessions.pop(uid)).total_seconds() / 60
            stats = load("stats"); gid = str(member.guild.id)
            stats.setdefault(gid, {}).setdefault(uid, {"messages": 0, "vocal_minutes": 0, "vocal_history": []})
            stats[gid][uid]["vocal_minutes"] = stats[gid][uid].get("vocal_minutes", 0) + mins
            now = datetime.datetime.utcnow()
            hist = stats[gid][uid].get("vocal_history", [])
            hist.append({"date": now.strftime("%d/%m"), "minutes": round(mins, 1)})
            stats[gid][uid]["vocal_history"] = hist[-30:]
            save("stats", stats)

@bot.command()
async def stats(ctx, m: discord.Member = None):
    if not await check_lic(ctx): return
    m = m or ctx.author
    data = load("stats").get(str(ctx.guild.id), {}).get(str(m.id), {"messages": 0, "vocal_minutes": 0})
    vocal = data.get("vocal_minutes", 0)
    if str(m.id) in vocal_sessions:
        vocal += (datetime.datetime.utcnow() - vocal_sessions[str(m.id)]).total_seconds() / 60
    msgs = data.get("messages", 0)
    h, mn = int(vocal)//60, int(vocal)%60
    e = make_embed(ctx.guild.id, f"📊 Stats de {m.display_name}")
    e.set_thumbnail(url=m.display_avatar.url)
    e.add_field(name="💬 Messages", value=f"**{msgs:,}**", inline=True)
    e.add_field(name="🎙️ Temps vocal", value=f"**{h}h {mn}min**", inline=True)
    await ctx.send(embed=e)

@bot.command()
async def topstats(ctx):
    if not await check_lic(ctx): return
    data = load("stats").get(str(ctx.guild.id), {})
    if not data: return await ctx.send("📭 Aucune stat.")
    top_msg = sorted(data.items(), key=lambda x: x[1].get("messages",0), reverse=True)[:3]
    top_voc = sorted(data.items(), key=lambda x: x[1].get("vocal_minutes",0), reverse=True)[:3]
    medailles = ["🥇","🥈","🥉"]

    e_msg = make_embed(ctx.guild.id, "💬 Top 3 Messages", color=0x2ecc71)
    if top_msg:
        first = ctx.guild.get_member(int(top_msg[0][0]))
        if first: e_msg.set_thumbnail(url=first.display_avatar.url)
    desc_m = ""
    for i,(uid,d) in enumerate(top_msg):
        mm = ctx.guild.get_member(int(uid)); nom = mm.display_name if mm else "Inconnu"
        desc_m += f"{medailles[i]} **{nom}** — `{d.get('messages',0):,}` msgs\n"
    e_msg.description = desc_m

    e_voc = make_embed(ctx.guild.id, "🎙️ Top 3 Vocal", color=0x9b59b6)
    if top_voc:
        first_v = ctx.guild.get_member(int(top_voc[0][0]))
        if first_v: e_voc.set_thumbnail(url=first_v.display_avatar.url)
    desc_v = ""
    for i,(uid,d) in enumerate(top_voc):
        mm = ctx.guild.get_member(int(uid)); mins = d.get("vocal_minutes",0)
        nom = mm.display_name if mm else "Inconnu"
        desc_v += f"{medailles[i]} **{nom}** — `{int(mins)//60}h {int(mins)%60}min`\n"
    e_voc.description = desc_v

    await ctx.send(embed=e_msg); await ctx.send(embed=e_voc)

@bot.command()
async def graphvocal(ctx, m: discord.Member = None):
    """Affiche un graphique de l'activité vocale sur 30 jours."""
    if not await check_lic(ctx): return
    m = m or ctx.author
    data = load("stats").get(str(ctx.guild.id), {}).get(str(m.id), {})
    hist = data.get("vocal_history", [])
    if not hist: return await ctx.send("📭 Pas assez de données.")

    dates = [h["date"] for h in hist]
    minutes = [h["minutes"] for h in hist]

    fig, ax = plt.subplots(figsize=(10, 4), facecolor="#2c2f33")
    ax.set_facecolor("#2c2f33")
    ax.plot(dates, minutes, color="#7289da", linewidth=2, marker="o", markersize=4)
    ax.fill_between(range(len(dates)), minutes, alpha=0.3, color="#7289da")
    ax.set_xticks(range(len(dates))); ax.set_xticklabels(dates, rotation=45, color="white", fontsize=7)
    ax.tick_params(colors="white"); ax.spines[:].set_color("#7289da")
    ax.set_title(f"🎙️ Activité vocale de {m.display_name}", color="white", fontsize=12)
    ax.set_ylabel("Minutes", color="white")
    plt.tight_layout()

    buf = io.BytesIO(); plt.savefig(buf, format="png", dpi=100); buf.seek(0); plt.close()
    await ctx.send(file=discord.File(buf, "graphvocal.png"))

# ═══════════════════════════════════════════════════════
#  ÉCONOMIE
# ═══════════════════════════════════════════════════════
def get_wallet(gid, uid):
    eco = load("economy"); return eco.get(str(gid), {}).get(str(uid), {"cash": 0, "bank": 0, "inventory": []})

def set_wallet(gid, uid, data):
    eco = load("economy"); eco.setdefault(str(gid), {})[str(uid)] = data; save("economy", eco)

MONNAIE = "🪙"

@bot.command()
async def solde(ctx, m: discord.Member = None):
    if not await check_lic(ctx): return
    m = m or ctx.author
    w = get_wallet(ctx.guild.id, m.id)
    e = make_embed(ctx.guild.id, f"💰 Solde de {m.display_name}")
    e.set_thumbnail(url=m.display_avatar.url)
    e.add_field(name="👝 Cash", value=f"{w['cash']:,} {MONNAIE}", inline=True)
    e.add_field(name="🏦 Banque", value=f"{w['bank']:,} {MONNAIE}", inline=True)
    e.add_field(name="💎 Total", value=f"{w['cash']+w['bank']:,} {MONNAIE}", inline=True)
    await ctx.send(embed=e)

@bot.command()
async def daily(ctx):
    if not await check_lic(ctx): return
    eco = load("economy"); gid, uid = str(ctx.guild.id), str(ctx.author.id)
    eco.setdefault(gid, {}).setdefault(uid, {"cash": 0, "bank": 0, "inventory": [], "last_daily": None})
    last = eco[gid][uid].get("last_daily")
    if last:
        diff = (datetime.datetime.utcnow() - datetime.datetime.fromisoformat(last)).total_seconds()
        if diff < 86400:
            rem = int(86400 - diff); h, m2 = rem//3600, (rem%3600)//60
            return await ctx.send(f"⏰ Daily déjà récupéré ! Reviens dans **{h}h {m2}min**.")
    gain = random.randint(100, 300)
    eco[gid][uid]["cash"] += gain; eco[gid][uid]["last_daily"] = datetime.datetime.utcnow().isoformat()
    save("economy", eco)
    await ctx.send(f"✅ Daily récupéré ! +**{gain}** {MONNAIE}")

@bot.command()
async def travail(ctx):
    if not await check_lic(ctx): return
    eco = load("economy"); gid, uid = str(ctx.guild.id), str(ctx.author.id)
    eco.setdefault(gid, {}).setdefault(uid, {"cash": 0, "bank": 0, "inventory": [], "last_work": None})
    last = eco[gid][uid].get("last_work")
    if last:
        diff = (datetime.datetime.utcnow() - datetime.datetime.fromisoformat(last)).total_seconds()
        if diff < 3600:
            rem = int(3600-diff); m2, s = rem//60, rem%60
            return await ctx.send(f"⏰ Reviens dans **{m2}min {s}s** pour retravailler.")
    jobs = ["développeur","livreur","cuisinier","streamer","designer","trader","musicien","photographe"]
    job = random.choice(jobs); gain = random.randint(30, 100)
    eco[gid][uid]["cash"] += gain; eco[gid][uid]["last_work"] = datetime.datetime.utcnow().isoformat()
    save("economy", eco)
    await ctx.send(f"💼 Tu as travaillé comme **{job}** et gagné **{gain}** {MONNAIE} !")

@bot.command()
async def vol(ctx, cible: discord.Member):
    if not await check_lic(ctx): return
    if cible.id == ctx.author.id: return await ctx.send("❌ Tu ne peux pas te voler toi-même !")
    w_auteur = get_wallet(ctx.guild.id, ctx.author.id)
    w_cible = get_wallet(ctx.guild.id, cible.id)
    if w_cible["cash"] < 50: return await ctx.send(f"❌ **{cible.display_name}** n'a pas assez d'argent.")
    if random.random() < 0.4:
        penalite = random.randint(50, 150)
        w_auteur["cash"] = max(0, w_auteur["cash"]-penalite)
        set_wallet(ctx.guild.id, ctx.author.id, w_auteur)
        return await ctx.send(f"🚔 Tu t'es fait attraper ! Tu paies **{penalite}** {MONNAIE} d'amende.")
    vol_amount = random.randint(10, min(100, w_cible["cash"]))
    w_auteur["cash"] += vol_amount; w_cible["cash"] -= vol_amount
    set_wallet(ctx.guild.id, ctx.author.id, w_auteur); set_wallet(ctx.guild.id, cible.id, w_cible)
    await ctx.send(f"💰 Tu as volé **{vol_amount}** {MONNAIE} à **{cible.display_name}** !")

@bot.command()
async def pay(ctx, cible: discord.Member, montant: int):
    if not await check_lic(ctx): return
    if montant <= 0: return await ctx.send("❌ Montant invalide.")
    if cible.id == ctx.author.id: return await ctx.send("❌ Tu ne peux pas te payer toi-même !")
    w = get_wallet(ctx.guild.id, ctx.author.id)
    if w["cash"] < montant: return await ctx.send("❌ Pas assez d'argent.")
    w_cible = get_wallet(ctx.guild.id, cible.id)
    w["cash"] -= montant; w_cible["cash"] += montant
    set_wallet(ctx.guild.id, ctx.author.id, w); set_wallet(ctx.guild.id, cible.id, w_cible)
    await ctx.send(f"✅ Tu as envoyé **{montant}** {MONNAIE} à {cible.mention} !")

@bot.command()
async def deposer(ctx, montant: int):
    if not await check_lic(ctx): return
    w = get_wallet(ctx.guild.id, ctx.author.id)
    if montant <= 0 or montant > w["cash"]: return await ctx.send("❌ Montant invalide.")
    w["cash"] -= montant; w["bank"] += montant
    set_wallet(ctx.guild.id, ctx.author.id, w)
    await ctx.send(f"🏦 **{montant}** {MONNAIE} déposés en banque.")

@bot.command()
async def retirer(ctx, montant: int):
    if not await check_lic(ctx): return
    w = get_wallet(ctx.guild.id, ctx.author.id)
    if montant <= 0 or montant > w["bank"]: return await ctx.send("❌ Montant invalide.")
    w["bank"] -= montant; w["cash"] += montant
    set_wallet(ctx.guild.id, ctx.author.id, w)
    await ctx.send(f"💸 **{montant}** {MONNAIE} retirés de la banque.")

@bot.command()
async def richesse(ctx):
    if not await check_lic(ctx): return
    eco = load("economy").get(str(ctx.guild.id), {})
    top = sorted(eco.items(), key=lambda x: x[1].get("cash",0)+x[1].get("bank",0), reverse=True)[:10]
    medailles = ["🥇","🥈","🥉"]+["🔹"]*7
    e = make_embed(ctx.guild.id, f"💰 Top Richesse — {bot_name(ctx.guild.id)}")
    desc = ""
    for i,(uid,d) in enumerate(top):
        mm = ctx.guild.get_member(int(uid)); nom = mm.display_name if mm else "Inconnu"
        total = d.get("cash",0)+d.get("bank",0)
        desc += f"{medailles[i]} **{nom}** — `{total:,}` {MONNAIE}\n"
    e.description = desc; await ctx.send(embed=e)

@bot.command()
async def shop(ctx):
    if not await check_lic(ctx): return
    cfg = get_cfg(ctx.guild.id)
    items = cfg.get("shop_items", {})
    if not items:
        return await ctx.send(f"📭 Le shop est vide. Utilise `!additem <nom> <prix> <description>` pour ajouter des items.")
    e = make_embed(ctx.guild.id, f"🛒 Shop — {bot_name(ctx.guild.id)}")
    for nom, info in items.items():
        e.add_field(name=f"{nom} — {info['prix']:,} {MONNAIE}", value=info.get("desc",""), inline=False)
    await ctx.send(embed=e)

@bot.command()
@commands.has_permissions(administrator=True)
async def additem(ctx, nom: str, prix: int, *, desc: str = ""):
    if not await check_lic(ctx): return
    cfg = load("config"); gid = str(ctx.guild.id)
    cfg.setdefault(gid, {}).setdefault("shop_items", {})[nom] = {"prix": prix, "desc": desc}
    save("config", cfg); await ctx.send(f"✅ Item **{nom}** ajouté au shop pour **{prix}** {MONNAIE} !")

@bot.command()
async def acheter(ctx, *, nom: str):
    if not await check_lic(ctx): return
    items = get_cfg(ctx.guild.id).get("shop_items", {})
    if nom not in items: return await ctx.send("❌ Item introuvable.")
    prix = items[nom]["prix"]
    w = get_wallet(ctx.guild.id, ctx.author.id)
    if w["cash"] < prix: return await ctx.send(f"❌ Pas assez d'argent. Il te faut **{prix}** {MONNAIE}.")
    w["cash"] -= prix; w.setdefault("inventory", []).append(nom)
    set_wallet(ctx.guild.id, ctx.author.id, w)
    await ctx.send(f"✅ Tu as acheté **{nom}** pour **{prix}** {MONNAIE} !")

@bot.command()
async def inventaire(ctx, m: discord.Member = None):
    if not await check_lic(ctx): return
    m = m or ctx.author
    w = get_wallet(ctx.guild.id, m.id)
    inv = w.get("inventory", [])
    if not inv: return await ctx.send(f"📭 **{m.display_name}** n'a rien dans son inventaire.")
    from collections import Counter
    counts = Counter(inv)
    e = make_embed(ctx.guild.id, f"🎒 Inventaire de {m.display_name}")
    e.description = "\n".join([f"• **{item}** x{count}" for item,count in counts.items()])
    await ctx.send(embed=e)

# ═══════════════════════════════════════════════════════
#  JEUX
# ═══════════════════════════════════════════════════════
@bot.command()
async def coinflip(ctx, mise: int = 0):
    if not await check_lic(ctx): return
    if mise < 0: return await ctx.send("❌ Mise invalide.")
    if mise > 0:
        w = get_wallet(ctx.guild.id, ctx.author.id)
        if w["cash"] < mise: return await ctx.send("❌ Pas assez d'argent.")
    resultat = random.choice(["Pile 🪙", "Face 🪙"])
    gagné = random.random() > 0.5
    msg = f"La pièce tombe sur **{resultat}** !"
    if mise > 0:
        w = get_wallet(ctx.guild.id, ctx.author.id)
        if gagné: w["cash"] += mise; msg += f"\n✅ Tu gagnes **{mise}** {MONNAIE} !"
        else: w["cash"] -= mise; msg += f"\n❌ Tu perds **{mise}** {MONNAIE} !"
        set_wallet(ctx.guild.id, ctx.author.id, w)
    await ctx.send(msg)

@bot.command()
async def des(ctx, nb: int = 6):
    if not await check_lic(ctx): return
    if nb < 2: return await ctx.send("❌ Minimum 2 faces.")
    r = random.randint(1, nb)
    await ctx.send(f"🎲 Tu lances un d{nb} et obtiens : **{r}**")

@bot.command()
async def pfc(ctx, choix: str):
    """Pierre, Feuille, Ciseaux. Usage : !pfc pierre/feuille/ciseaux"""
    if not await check_lic(ctx): return
    options = ["pierre", "feuille", "ciseaux"]
    choix = choix.lower()
    if choix not in options: return await ctx.send("❌ Choix : `pierre`, `feuille`, `ciseaux`")
    bot_choix = random.choice(options)
    emojis = {"pierre": "🪨", "feuille": "📄", "ciseaux": "✂️"}
    if choix == bot_choix: result = "🤝 Égalité !"
    elif (choix == "pierre" and bot_choix == "ciseaux") or (choix == "feuille" and bot_choix == "pierre") or (choix == "ciseaux" and bot_choix == "feuille"):
        result = "✅ Tu gagnes !"
    else: result = "❌ Tu perds !"
    await ctx.send(f"Tu : {emojis[choix]} | Bot : {emojis[bot_choix]}\n**{result}**")

@bot.command()
async def roulette(ctx, mise: int, couleur: str):
    """Parie sur rouge ou noir. Usage : !roulette <mise> rouge/noir"""
    if not await check_lic(ctx): return
    if couleur not in ["rouge","noir"]: return await ctx.send("❌ Choix : `rouge` ou `noir`")
    w = get_wallet(ctx.guild.id, ctx.author.id)
    if w["cash"] < mise: return await ctx.send("❌ Pas assez d'argent.")
    numero = random.randint(0, 36)
    if numero == 0: res_couleur = "vert"
    elif numero % 2 == 0: res_couleur = "noir"
    else: res_couleur = "rouge"
    emojis = {"rouge": "🔴", "noir": "⚫", "vert": "🟢"}
    if res_couleur == couleur:
        w["cash"] += mise
        set_wallet(ctx.guild.id, ctx.author.id, w)
        await ctx.send(f"🎰 Numéro **{numero}** {emojis[res_couleur]}\n✅ Tu gagnes **{mise}** {MONNAIE} !")
    else:
        w["cash"] -= mise
        set_wallet(ctx.guild.id, ctx.author.id, w)
        await ctx.send(f"🎰 Numéro **{numero}** {emojis[res_couleur]}\n❌ Tu perds **{mise}** {MONNAIE} !")

blackjack_games = {}

@bot.command()
async def blackjack(ctx, mise: int):
    """Lance une partie de Blackjack."""
    if not await check_lic(ctx): return
    w = get_wallet(ctx.guild.id, ctx.author.id)
    if w["cash"] < mise: return await ctx.send("❌ Pas assez d'argent.")
    deck = [2,3,4,5,6,7,8,9,10,10,10,10,11]*4; random.shuffle(deck)
    joueur = [deck.pop(), deck.pop()]; croupier = [deck.pop(), deck.pop()]
    blackjack_games[ctx.author.id] = {"mise": mise, "joueur": joueur, "croupier": croupier, "deck": deck}
    def score(main):
        s = sum(main)
        aces = main.count(11)
        while s > 21 and aces: s -= 10; aces -= 1
        return s
    e = make_embed(ctx.guild.id, "🃏 Blackjack")
    e.add_field(name="Tes cartes", value=f"{joueur} = **{score(joueur)}**", inline=True)
    e.add_field(name="Croupier", value=f"[{croupier[0]}, ?]", inline=True)
    e.add_field(name="Commandes", value="`!bj hit` — Tirer | `!bj stand` — Rester", inline=False)
    await ctx.send(embed=e)

@bot.command()
async def bj(ctx, action: str):
    if not await check_lic(ctx): return
    if ctx.author.id not in blackjack_games: return await ctx.send("❌ Lance d'abord `!blackjack <mise>`")
    game = blackjack_games[ctx.author.id]
    def score(main):
        s = sum(main); aces = main.count(11)
        while s > 21 and aces: s -= 10; aces -= 1
        return s
    w = get_wallet(ctx.guild.id, ctx.author.id)
    if action == "hit":
        game["joueur"].append(game["deck"].pop())
        s = score(game["joueur"])
        if s > 21:
            w["cash"] -= game["mise"]; set_wallet(ctx.guild.id, ctx.author.id, w)
            del blackjack_games[ctx.author.id]
            return await ctx.send(f"🃏 Tes cartes : {game['joueur']} = **{s}**\n💥 Bust ! Tu perds **{game['mise']}** {MONNAIE} !")
        await ctx.send(f"🃏 Tes cartes : {game['joueur']} = **{s}**\n`!bj hit` ou `!bj stand`")
    elif action == "stand":
        while score(game["croupier"]) < 17: game["croupier"].append(game["deck"].pop())
        sj = score(game["joueur"]); sc = score(game["croupier"])
        if sc > 21 or sj > sc:
            w["cash"] += game["mise"]; msg = f"✅ Tu gagnes **{game['mise']}** {MONNAIE} !"
        elif sj == sc: msg = "🤝 Égalité !"
        else:
            w["cash"] -= game["mise"]; msg = f"❌ Tu perds **{game['mise']}** {MONNAIE} !"
        set_wallet(ctx.guild.id, ctx.author.id, w)
        del blackjack_games[ctx.author.id]
        await ctx.send(f"🃏 Toi : {game['joueur']} = **{sj}** | Croupier : {game['croupier']} = **{sc}**\n{msg}")

devinette_games = {}
@bot.command()
async def devinette(ctx):
    if not await check_lic(ctx): return
    nb = random.randint(1, 100)
    devinette_games[ctx.author.id] = {"nb": nb, "essais": 0, "channel": ctx.channel.id}
    await ctx.send(f"🔢 J'ai choisi un nombre entre 1 et 100. Tu as 7 essais !\nRéponds avec `!guess <nombre>`")

@bot.command()
async def guess(ctx, nb: int):
    if not await check_lic(ctx): return
    if ctx.author.id not in devinette_games: return await ctx.send("❌ Lance d'abord `!devinette`")
    game = devinette_games[ctx.author.id]; game["essais"] += 1
    if nb == game["nb"]:
        gain = max(10, 100 - game["essais"]*10)
        w = get_wallet(ctx.guild.id, ctx.author.id); w["cash"] += gain
        set_wallet(ctx.guild.id, ctx.author.id, w)
        del devinette_games[ctx.author.id]
        return await ctx.send(f"✅ Bravo ! C'était **{game['nb']}** ! Tu gagnes **{gain}** {MONNAIE} en {game['essais']} essai(s) !")
    if game["essais"] >= 7:
        del devinette_games[ctx.author.id]
        return await ctx.send(f"❌ Perdu ! C'était **{game['nb']}**.")
    hint = "📈 Plus grand !" if nb < game["nb"] else "📉 Plus petit !"
    await ctx.send(f"{hint} Essai {game['essais']}/7.")

pendu_games = {}
MOTS_PENDU = ["discord","python","serveur","moderation","giveaway","economie","blackjack","permission","developpeur","commande"]
@bot.command()
async def pendu(ctx):
    if not await check_lic(ctx): return
    mot = random.choice(MOTS_PENDU)
    pendu_games[ctx.author.id] = {"mot": mot, "tries": [], "errors": 0}
    affiche = " ".join(["_"]*len(mot))
    await ctx.send(f"🎯 Pendu ! Mot de {len(mot)} lettres\n`{affiche}`\nTape `!lettre <lettre>` pour deviner !")

@bot.command()
async def lettre(ctx, l: str):
    if not await check_lic(ctx): return
    if ctx.author.id not in pendu_games: return await ctx.send("❌ Lance d'abord `!pendu`")
    l = l.lower()[0]; game = pendu_games[ctx.author.id]
    if l in game["tries"]: return await ctx.send("❌ Lettre déjà essayée !")
    game["tries"].append(l)
    if l not in game["mot"]: game["errors"] += 1
    affiche = " ".join([c if c in game["tries"] else "_" for c in game["mot"]])
    pendus = ["😊","😐","😟","😰","😨","😱","💀"]
    if game["errors"] >= 6:
        del pendu_games[ctx.author.id]
        return await ctx.send(f"💀 Perdu ! Le mot était **{game['mot']}**.")
    if "_" not in affiche:
        del pendu_games[ctx.author.id]
        gain = 50; w = get_wallet(ctx.guild.id, ctx.author.id); w["cash"] += gain
        set_wallet(ctx.guild.id, ctx.author.id, w)
        return await ctx.send(f"✅ Bravo ! Le mot était **{game['mot']}** ! +{gain} {MONNAIE}")
    await ctx.send(f"{pendus[game['errors']]} `{affiche}`\nErreurs: {game['errors']}/6 | Essayées: {', '.join(game['tries'])}")

# ═══════════════════════════════════════════════════════
#  VOTE 2 FAME + DUEL
# ═══════════════════════════════════════════════════════
@bot.command()
@commands.has_permissions(manage_messages=True)
async def nomine(ctx, m: discord.Member):
    if not await check_lic(ctx): return
    if m.bot: return await ctx.send("❌ Impossible de nominer un bot.")
    data = load("fame"); gid = str(ctx.guild.id)
    e = make_embed(ctx.guild.id, f"⭐ Vote de Fame — {m.display_name}",
        f"Réagis avec ⭐ pour voter pour {m.mention} !\n🔒 1 vote par personne — pas de vote pour soi-même.")
    e.set_thumbnail(url=m.display_avatar.url)
    e.set_footer(text=f"user_id:{m.id}")
    msg = await ctx.send(embed=e); await msg.add_reaction("⭐")
    data.setdefault(gid, {}).setdefault("vote_message", str(msg.id))
    save("fame", data)
    try: await ctx.message.delete()
    except: pass

@bot.command()
async def topfame(ctx):
    if not await check_lic(ctx): return
    data = load("fame").get(str(ctx.guild.id), {}).get("votes", {})
    if not data: return await ctx.send("📭 Aucun vote.")
    top = sorted(data.items(), key=lambda x: x[1], reverse=True)[:10]
    medailles = ["🥇","🥈","🥉"]+["🔹"]*7
    e = make_embed(ctx.guild.id, "🏆 Hall of Fame")
    if top:
        first = ctx.guild.get_member(int(top[0][0]))
        if first: e.set_thumbnail(url=first.display_avatar.url)
    desc = ""
    for i,(uid,v) in enumerate(top):
        mm = ctx.guild.get_member(int(uid)); nom = mm.display_name if mm else "Inconnu"
        desc += f"{medailles[i]} **{nom}** — `{v}` vote{'s' if v>1 else ''} ⭐\n"
    e.description = desc; await ctx.send(embed=e)

@bot.command()
async def mafame(ctx):
    if not await check_lic(ctx): return
    data = load("fame").get(str(ctx.guild.id), {})
    votes = data.get("votes", {}).get(str(ctx.author.id), 0)
    a_vote = str(ctx.author.id) in data.get("voters", {})
    e = make_embed(ctx.guild.id, f"⭐ Fame de {ctx.author.display_name}")
    e.set_thumbnail(url=ctx.author.display_avatar.url)
    e.add_field(name="⭐ Votes reçus", value=str(votes), inline=True)
    e.add_field(name="🗳️ A voté ?", value="✅ Oui" if a_vote else "❌ Non", inline=True)
    await ctx.send(embed=e)

@bot.command()
async def duel(ctx, m1: discord.Member, m2: discord.Member):
    if not await check_lic(ctx): return
    if m1.bot or m2.bot: return await ctx.send("❌ Pas de bot dans un duel.")
    if m1.id == m2.id: return await ctx.send("❌ Même personne !")

    roles1 = [r.mention for r in m1.roles if r.name != "@everyone"]
    roles2 = [r.mention for r in m2.roles if r.name != "@everyone"]

    e_vote = make_embed(ctx.guild.id, "⚔️ DUEL DE FAME",
        f"**{m1.display_name}** 🔴 VS 🔵 **{m2.display_name}**\n\n🔴 = Vote pour **{m1.display_name}**\n🔵 = Vote pour **{m2.display_name}**\n\n🔒 1 vote par personne")

    e1 = make_embed(ctx.guild.id, f"🔴 {m1.display_name}")
    e1.set_thumbnail(url=m1.display_avatar.url)
    e1.add_field(name="📅 Sur le serv", value=m1.joined_at.strftime("%d/%m/%Y") if m1.joined_at else "?", inline=True)
    e1.add_field(name="🎂 Compte", value=m1.created_at.strftime("%d/%m/%Y"), inline=True)
    e1.add_field(name=f"🎭 Rôles ({len(roles1)})", value=", ".join(roles1) if roles1 else "Aucun", inline=False)

    e2 = make_embed(ctx.guild.id, f"🔵 {m2.display_name}")
    e2.set_thumbnail(url=m2.display_avatar.url)
    e2.add_field(name="📅 Sur le serv", value=m2.joined_at.strftime("%d/%m/%Y") if m2.joined_at else "?", inline=True)
    e2.add_field(name="🎂 Compte", value=m2.created_at.strftime("%d/%m/%Y"), inline=True)
    e2.add_field(name=f"🎭 Rôles ({len(roles2)})", value=", ".join(roles2) if roles2 else "Aucun", inline=False)

    await ctx.send(embed=e_vote); await ctx.send(embed=e1)
    msg = await ctx.send(embed=e2)
    await msg.add_reaction("🔴"); await msg.add_reaction("🔵")

    duels = load("duels"); gid = str(ctx.guild.id)
    duels.setdefault(gid, {})[str(msg.id)] = {"u1": str(m1.id), "u2": str(m2.id), "v1": 0, "v2": 0}
    save("duels", duels)

@bot.command()
async def resultatduel(ctx, m1: discord.Member, m2: discord.Member):
    if not await check_lic(ctx): return
    duels = load("duels").get(str(ctx.guild.id), {})
    found = None
    for mid, d in duels.items():
        if (d["u1"]==str(m1.id) and d["u2"]==str(m2.id)) or (d["u1"]==str(m2.id) and d["u2"]==str(m1.id)):
            found = d; break
    if not found: return await ctx.send("❌ Aucun duel trouvé.")
    v1, v2 = found["v1"], found["v2"]
    if v1 > v2: gagnant, perdant, vg, vp = m1, m2, v1, v2
    elif v2 > v1: gagnant, perdant, vg, vp = m2, m1, v2, v1
    else: return await ctx.send(f"🤝 Égalité ! {m1.mention} et {m2.mention} ont **{v1}** vote(s) chacun.")
    e = make_embed(ctx.guild.id, "🏆 Résultat du Duel", f"🏆 **{gagnant.display_name}** remporte le duel !", color=0xf1c40f)
    e.set_thumbnail(url=gagnant.display_avatar.url)
    e.add_field(name=f"🏆 {gagnant.display_name}", value=f"{vg} vote(s)", inline=True)
    e.add_field(name=f"💀 {perdant.display_name}", value=f"{vp} vote(s)", inline=True)
    await ctx.send(embed=e)

@bot.event
async def on_reaction_add(reaction, user):
    if user.bot: return
    gid = str(reaction.message.guild.id)

    # Duel votes
    duels = load("duels").get(gid, {})
    if str(reaction.message.id) in duels:
        d = duels[str(reaction.message.id)]
        voters = load("duel_voters")
        voters.setdefault(str(reaction.message.id), {})
        if str(user.id) in voters[str(reaction.message.id)]:
            await reaction.remove(user); return
        if str(reaction.emoji) == "🔴":
            if str(user.id) == d["u1"]: await reaction.remove(user); return
            d["v1"] += 1
        elif str(reaction.emoji) == "🔵":
            if str(user.id) == d["u2"]: await reaction.remove(user); return
            d["v2"] += 1
        else: return
        voters[str(reaction.message.id)][str(user.id)] = str(reaction.emoji)
        save("duel_voters", voters); save("duels", load("duels") | {gid: duels}); return

    # Fame vote
    fame = load("fame")
    if str(reaction.message.id) == fame.get(gid, {}).get("vote_message"):
        if str(reaction.emoji) != "⭐": await reaction.remove(user); return
        if str(user.id) in fame.get(gid, {}).get("voters", {}):
            await reaction.remove(user)
            try: await user.send("❌ Tu as déjà voté !")
            except: pass
            return
        target_id = None
        for embed in reaction.message.embeds:
            if embed.footer and embed.footer.text and "user_id:" in embed.footer.text:
                target_id = embed.footer.text.replace("user_id:","").strip()
        if not target_id: return
        if str(user.id) == target_id: await reaction.remove(user); return
        fame.setdefault(gid, {}).setdefault("voters", {})[str(user.id)] = target_id
        fame[gid].setdefault("votes", {})[target_id] = fame[gid]["votes"].get(target_id, 0) + 1
        save("fame", fame)

    # Ticket
    cfg = load("config").get(gid, {})
    if str(reaction.message.id) == cfg.get("ticket_message") and str(reaction.emoji) == "🎟️":
        guild = reaction.message.guild
        existing = discord.utils.get(guild.text_channels, name=f"ticket-{user.name.lower().replace(' ','-')}")
        if existing:
            try: await user.send(f"❌ Ticket déjà ouvert : {existing.mention}")
            except: pass
            await reaction.remove(user); return
        cat = guild.get_channel(int(cfg["ticket_category"])) if cfg.get("ticket_category") else None
        overwrites = {guild.default_role: discord.PermissionOverwrite(read_messages=False),
                      user: discord.PermissionOverwrite(read_messages=True, send_messages=True),
                      guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True)}
        ch = await guild.create_text_channel(f"ticket-{user.name.lower().replace(' ','-')}", overwrites=overwrites, category=cat)
        e = make_embed(guild.id, "🎟️ Ticket ouvert", f"Bonjour {user.mention} !\nDécris ton problème.\n`!closeticket` pour fermer.", color=0x2ecc71)
        await ch.send(embed=e); await reaction.remove(user)

# ═══════════════════════════════════════════════════════
#  TICKETS
# ═══════════════════════════════════════════════════════
@bot.command()
@commands.has_permissions(administrator=True)
async def setticket(ctx, category: discord.CategoryChannel = None):
    if not await check_lic(ctx): return
    cfg = load("config"); gid = str(ctx.guild.id)
    cfg.setdefault(gid, {})
    if category: cfg[gid]["ticket_category"] = str(category.id)
    e = make_embed(ctx.guild.id, "🎟️ Support", "Clique sur 🎟️ pour ouvrir un ticket !")
    msg = await ctx.send(embed=e); await msg.add_reaction("🎟️")
    cfg[gid]["ticket_message"] = str(msg.id); save("config", cfg)
    try: await ctx.message.delete()
    except: pass

@bot.command()
async def closeticket(ctx):
    if not await check_lic(ctx): return
    if not ctx.channel.name.startswith("ticket-"): return await ctx.send("❌ Pas un salon ticket.")
    await ctx.send("🔒 Fermeture dans 5s...")
    await asyncio.sleep(5); await ctx.channel.delete()

# ═══════════════════════════════════════════════════════
#  SÉCURITÉ
# ═══════════════════════════════════════════════════════
@bot.command()
@commands.has_permissions(administrator=True)
async def antiraid(ctx, mode: str):
    if not await check_lic(ctx): return
    set_cfg(ctx.guild.id, "antiraid", mode.lower()=="on")
    await ctx.send(f"🛡️ Anti-raid **{'activé ✅' if mode.lower()=='on' else 'désactivé ❌'}**")

@bot.command()
@commands.has_permissions(administrator=True)
async def antispam(ctx, mode: str):
    if not await check_lic(ctx): return
    set_cfg(ctx.guild.id, "antispam", mode.lower()=="on")
    await ctx.send(f"🛡️ Anti-spam **{'activé ✅' if mode.lower()=='on' else 'désactivé ❌'}**")

# ═══════════════════════════════════════════════════════
#  GIVEAWAY
# ═══════════════════════════════════════════════════════
@bot.command()
@commands.has_permissions(manage_messages=True)
async def gcreate(ctx, duree: int, *, lot: str):
    if not await check_lic(ctx): return
    fin = datetime.datetime.utcnow() + datetime.timedelta(minutes=duree)
    e = make_embed(ctx.guild.id, "🎉 GIVEAWAY",
        f"🏆 **{lot}**\n\nRéagis avec 🎉 !\n⏰ **{duree} minute(s)**\n👤 {ctx.author.mention}", color=0xf1c40f)
    e.timestamp = fin; e.set_footer(text=f"{bot_name(ctx.guild.id)} | Fin le")
    msg = await ctx.send(embed=e); await msg.add_reaction("🎉")
    gw = load("giveaways"); gw[str(msg.id)] = {"channel": str(ctx.channel.id), "lot": lot, "actif": True}
    save("giveaways", gw)
    await asyncio.sleep(duree*60)
    gw = load("giveaways")
    if gw.get(str(msg.id), {}).get("actif"): await _end_gw(msg.id, ctx.channel, lot)

async def _end_gw(mid, channel, lot):
    try:
        msg = await channel.fetch_message(mid)
        r = discord.utils.get(msg.reactions, emoji="🎉")
        users = [u async for u in r.users() if not u.bot]
        if not users: await channel.send("😢 Aucun participant !")
        else:
            g = random.choice(users)
            e = discord.Embed(title="🎉 Giveaway terminé !", description=f"🏆 {g.mention}\n🎁 **{lot}**\nFélicitations ! 🎊", color=0x2ecc71)
            await channel.send(embed=e)
        gw = load("giveaways"); gw[str(mid)]["actif"] = False; save("giveaways", gw)
    except Exception as ex: print(f"GW err: {ex}")

@bot.command()
@commands.has_permissions(manage_messages=True)
async def gend(ctx, msg_id: int):
    if not await check_lic(ctx): return
    gw = load("giveaways")
    if str(msg_id) not in gw: return await ctx.send("❌ Introuvable.")
    lot = gw[str(msg_id)]["lot"]; gw[str(msg_id)]["actif"] = False; save("giveaways", gw)
    await _end_gw(msg_id, ctx.channel, lot)

@bot.command()
@commands.has_permissions(manage_messages=True)
async def greroll(ctx, msg_id: int):
    if not await check_lic(ctx): return
    try:
        msg = await ctx.channel.fetch_message(msg_id)
        r = discord.utils.get(msg.reactions, emoji="🎉")
        users = [u async for u in r.users() if not u.bot]
        if not users: return await ctx.send("❌ Aucun participant.")
        await ctx.send(f"🎉 Nouveau gagnant : {random.choice(users).mention} !")
    except: await ctx.send("❌ Message introuvable.")

# ═══════════════════════════════════════════════════════
#  SONDAGES
# ═══════════════════════════════════════════════════════
@bot.command()
async def sondage(ctx, *, question: str):
    if not await check_lic(ctx): return
    e = make_embed(ctx.guild.id, f"📣 Sondage", question)
    e.set_footer(text=f"Sondage par {ctx.author.display_name}")
    msg = await ctx.send(embed=e)
    await msg.add_reaction("✅"); await msg.add_reaction("❌"); await msg.add_reaction("🤷")
    try: await ctx.message.delete()
    except: pass

@bot.command()
async def vote(ctx, *, question: str):
    if not await check_lic(ctx): return
    e = make_embed(ctx.guild.id, f"🗳️ Vote", question)
    e.set_footer(text=f"Vote par {ctx.author.display_name}")
    msg = await ctx.send(embed=e)
    for emoji in ["1️⃣","2️⃣","3️⃣","4️⃣","5️⃣"]: await msg.add_reaction(emoji)
    try: await ctx.message.delete()
    except: pass

# ═══════════════════════════════════════════════════════
#  DIVERS
# ═══════════════════════════════════════════════════════
@bot.command()
async def blague(ctx):
    if not await check_lic(ctx): return
    blagues = [
        "Pourquoi les plongeurs plongent-ils toujours en arrière ? Parce que sinon ils tomberaient dans le bateau !",
        "Un homme entre dans une bibliothèque et dit : 'Un steak frites et une bière.' Le bibliothécaire répond : 'Monsieur, ici c'est une bibliothèque.' L'homme chuchote : 'Pardon... un steak frites et une bière.'",
        "Qu'est-ce qu'un crocodile qui surveille la cour d'école ? Un sac à dents !",
        "Pourquoi l'épouvantail a eu un prix ? Parce qu'il était exceptionnel dans son domaine !",
        "C'est l'histoire d'un pingouin dans le désert... non, ça ne tient pas debout.",
        "Pourquoi les informaticiens confondent Halloween et Noël ? Parce que Oct 31 = Dec 25 !",
    ]
    await ctx.send(f"😂 {random.choice(blagues)}")

@bot.command()
async def meteo(ctx, *, ville: str):
    if not await check_lic(ctx): return
    async with aiohttp.ClientSession() as session:
        url = f"https://wttr.in/{ville}?format=j1"
        async with session.get(url) as resp:
            if resp.status != 200: return await ctx.send("❌ Ville introuvable.")
            data = await resp.json()
    current = data["current_condition"][0]
    temp = current["temp_C"]; desc = current["weatherDesc"][0]["value"]; hum = current["humidity"]
    e = make_embed(ctx.guild.id, f"🌍 Météo — {ville.capitalize()}")
    e.add_field(name="🌡️ Température", value=f"**{temp}°C**", inline=True)
    e.add_field(name="💧 Humidité", value=f"**{hum}%**", inline=True)
    e.add_field(name="☁️ Conditions", value=desc, inline=True)
    await ctx.send(embed=e)

rappels = []

@bot.command()
async def rappel(ctx, minutes: int, *, message: str):
    if not await check_lic(ctx): return
    fin = datetime.datetime.utcnow() + datetime.timedelta(minutes=minutes)
    rappels.append({"user_id": ctx.author.id, "channel_id": ctx.channel.id, "message": message, "fin": fin.isoformat()})
    await ctx.send(f"⏰ Rappel dans **{minutes} minute(s)** : *{message}*")

@tasks.loop(seconds=30)
async def check_reminders():
    now = datetime.datetime.utcnow()
    to_remove = []
    for r in rappels:
        if now >= datetime.datetime.fromisoformat(r["fin"]):
            ch = bot.get_channel(r["channel_id"])
            if ch:
                user = await bot.fetch_user(r["user_id"])
                await ch.send(f"⏰ Rappel pour {user.mention} : **{r['message']}**")
            to_remove.append(r)
    for r in to_remove: rappels.remove(r)

# ═══════════════════════════════════════════════════════
#  LANCEMENT
# ═══════════════════════════════════════════════════════
bot.run(TOKEN)
