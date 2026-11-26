"""
Role & Permission Control Center - a Discord bot

Run:   python bot.py
Then in your server type:  /panel

Token: set DISCORD_TOKEN, or put it in a file named token.txt next to this file,
or just paste it when the script asks.
"""
import asyncio
import os
import subprocess
import sys

try:
    import discord
except ImportError:  # first run: install discord.py automatically
    subprocess.check_call([sys.executable, "-m", "pip", "install", "discord.py"])
    import discord

from discord import app_commands
from discord.ext import commands

BLURPLE, GREEN, RED, GOLD = 0x5865F2, 0x57F287, 0xED4245, 0xFEE75C

# (label, overwrite attribute)
PERMS = [
    ("Send Messages", "send_messages"),
    ("Send in Threads", "send_messages_in_threads"),
    ("Attach Files / Photos", "attach_files"),
    ("Embeds / GIF Links", "embed_links"),
    ("Add Reactions", "add_reactions"),
    ("External Emojis", "use_external_emojis"),
    ("External Stickers", "use_external_stickers"),
    ("Create Threads", "create_public_threads"),
    ("Mention @everyone", "mention_everyone"),
    ("View Channel", "view_channel"),
    ("Voice: Connect", "connect"),
    ("Voice: Speak", "speak"),
]
LABELS = {attr: label for label, attr in PERMS}
PRESET_NO_CHAT = {"send_messages", "send_messages_in_threads", "attach_files",
                  "embed_links", "create_public_threads"}
PRESET_HIDE = {"view_channel"}

CHANNEL_TYPES = [
    discord.ChannelType.category, discord.ChannelType.text, discord.ChannelType.news,
    discord.ChannelType.voice, discord.ChannelType.stage_voice, discord.ChannelType.forum,
]

intents = discord.Intents.default()
bot = commands.Bot(command_prefix=commands.when_mentioned, intents=intents)


# ============================================================== helpers
def mentions(items, empty="*nothing selected yet*"):
    text = " ".join(i.mention for i in items)
    return text[:1020] if text else empty


def panel_embed(guild: discord.Guild) -> discord.Embed:
    e = discord.Embed(
        title="\U0001F6E1\uFE0F  Role & Permission Control Center",
        description="Manage roles and channel access in a few clicks.\nPick an action below.",
        colour=BLURPLE,
    )
    e.add_field(name="\u2795  Create Roles", value="Make many roles at once. Members are shown separately automatically.", inline=False)
    e.add_field(name="\U0001F512  Channel Permissions", value="Tick multiple roles, multiple channels/categories and multiple permissions.", inline=False)
    e.add_field(name="\U0001F4AC  Mute Chat  \u2022  \U0001F648  Hide Channels", value="One-click presets: no text, GIFs, photos or embeds, or hide completely.", inline=False)
    if guild.icon:
        e.set_thumbnail(url=guild.icon.url)
    e.set_footer(text=f"{guild.name}  \u2022  Admin only")
    return e


class OwnedView(discord.ui.View):
    """A view only its opener can use."""

    def __init__(self, author, timeout=900):
        super().__init__(timeout=timeout)
        self.author = author

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author.id:
            await interaction.response.send_message("This panel belongs to someone else. Use `/panel` for your own.", ephemeral=True)
            return False
        return True


async def go_panel(interaction: discord.Interaction):
    await interaction.response.edit_message(
        embed=panel_embed(interaction.guild), view=PanelView(interaction.user))


# ============================================================== main panel
class PanelView(OwnedView):
    @discord.ui.button(label="Create Roles", emoji="\u2795", style=discord.ButtonStyle.success, row=0)
    async def create(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(CreateRolesModal())

    @discord.ui.button(label="Channel Permissions", emoji="\U0001F512", style=discord.ButtonStyle.primary, row=0)
    async def custom(self, interaction: discord.Interaction, button: discord.ui.Button):
        await start_wizard(interaction, set())

    @discord.ui.button(label="Mute Chat", emoji="\U0001F4AC", style=discord.ButtonStyle.secondary, row=1)
    async def mute(self, interaction: discord.Interaction, button: discord.ui.Button):
        await start_wizard(interaction, set(PRESET_NO_CHAT))

    @discord.ui.button(label="Hide Channels", emoji="\U0001F648", style=discord.ButtonStyle.secondary, row=1)
    async def hide(self, interaction: discord.Interaction, button: discord.ui.Button):
        await start_wizard(interaction, set(PRESET_HIDE))

    @discord.ui.button(label="Show All Roles Separately", emoji="\U0001F308", style=discord.ButtonStyle.secondary, row=2)
    async def hoist(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True, thinking=True)
        me = interaction.guild.me
        done = 0
        for role in interaction.guild.roles:
            if role.is_default() or role.managed or role.hoist or role >= me.top_role:
                continue
            try:
                await role.edit(hoist=True, reason=f"Show separately - {interaction.user}")
                done += 1
                await asyncio.sleep(0.4)
            except discord.HTTPException:
                pass
        e = discord.Embed(title="\U0001F308  Done", colour=GREEN,
                          description=f"**{done}** role(s) now display their members separately.")
        await interaction.followup.send(embed=e, ephemeral=True)


# ============================================================== create roles
class CreateRolesModal(discord.ui.Modal, title="Create Roles"):
    names = discord.ui.TextInput(
        label="Role names (one per line or comma separated)",
        style=discord.TextStyle.paragraph,
        placeholder="Moderator\nHelper\nVIP\nMember",
        max_length=3000,
    )
    colour = discord.ui.TextInput(
        label="Colour hex (optional)", required=False, placeholder="#5865F2", max_length=7)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True, thinking=True)
        raw = self.names.value.replace(",", "\n").splitlines()
        wanted, seen = [], set()
        for n in raw:
            n = n.strip()[:100]
            if n and n.lower() not in seen:
                seen.add(n.lower())
                wanted.append(n)
        wanted = wanted[:50]

        colour = discord.Colour.default()
        if self.colour.value:
            try:
                colour = discord.Colour(int(self.colour.value.lstrip("#"), 16))
            except ValueError:
                return await interaction.followup.send("That colour isn't valid hex, e.g. `#5865F2`.", ephemeral=True)

        made, failed = [], []
        for name in wanted:
            try:
                role = await interaction.guild.create_role(
                    name=name, colour=colour, hoist=True, mentionable=False,
                    reason=f"Bulk create - {interaction.user}")
                made.append(role)
                await asyncio.sleep(0.4)
            except discord.HTTPException as e:
                failed.append(f"{name} ({e.text})")

        e = discord.Embed(title="\u2795  Roles created", colour=GREEN if made else RED)
        e.add_field(name=f"Created ({len(made)})", value=mentions(made, "none"), inline=False)
        e.add_field(name="Display", value="Members shown separately \u2714", inline=False)
        if failed:
            e.add_field(name=f"Failed ({len(failed)})", value="\n".join(failed)[:1000], inline=False)
        await interaction.followup.send(embed=e, ephemeral=True)


# ============================================================== permission wizard
class WizardState:
    def __init__(self, perms):
        self.channels: list = []
        self.roles: list = []
        self.perms: set = set(perms)
        self.mode = False  # False=deny, True=allow, None=reset


async def start_wizard(interaction: discord.Interaction, preset):
    state = WizardState(preset)
    view = TargetView(interaction.user, state)
    await interaction.response.edit_message(embed=view.embed(), view=view)


class TargetView(OwnedView):
    """Step 1: pick channels/categories and roles."""

    def __init__(self, author, state: WizardState):
        super().__init__(author)
        self.state = state
        self._refresh()

    def embed(self):
        s = self.state
        e = discord.Embed(
            title="\U0001F512  Step 1 of 2  \u2022  Choose targets",
            description="Pick **channels / categories** and the **roles** to change.\nYou can choose up to 25 of each.",
            colour=BLURPLE)
        e.add_field(name="\U0001F4C1  Channels & categories", value=mentions(s.channels), inline=False)
        e.add_field(name="\U0001F3AD  Roles", value=mentions(s.roles), inline=False)
        if s.perms:
            e.add_field(name="\u2699\uFE0F  Preset permissions", value=", ".join(LABELS[p] for p in s.perms), inline=False)
        return e

    def _refresh(self):
        s = self.state
        self.next_btn.disabled = not (s.channels and s.roles)
        try:
            self.channel_select.default_values = s.channels
            self.role_select.default_values = s.roles
        except Exception:
            pass

    @discord.ui.select(cls=discord.ui.ChannelSelect, channel_types=CHANNEL_TYPES,
                       placeholder="\U0001F4C1  Select channels / categories",
                       min_values=1, max_values=25, row=0)
    async def channel_select(self, interaction: discord.Interaction, select: discord.ui.ChannelSelect):
        chans = [interaction.guild.get_channel(c.id) for c in select.values]
        self.state.channels = [c for c in chans if c]
        self._refresh()
        await interaction.response.edit_message(embed=self.embed(), view=self)

    @discord.ui.select(cls=discord.ui.RoleSelect, placeholder="\U0001F3AD  Select roles",
                       min_values=1, max_values=25, row=1)
    async def role_select(self, interaction: discord.Interaction, select: discord.ui.RoleSelect):
        self.state.roles = list(select.values)
        self._refresh()
        await interaction.response.edit_message(embed=self.embed(), view=self)

    @discord.ui.button(label="Next", emoji="\u27A1\uFE0F", style=discord.ButtonStyle.primary, row=2, disabled=True)
    async def next_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        view = PermView(self.author, self.state)
        await interaction.response.edit_message(embed=view.embed(), view=view)

    @discord.ui.button(label="Home", emoji="\U0001F3E0", style=discord.ButtonStyle.secondary, row=2)
    async def home(self, interaction: discord.Interaction, button: discord.ui.Button):
        await go_panel(interaction)


class PermView(OwnedView):
    """Step 2: tick permissions (checkbox-style toggles), choose action, apply."""

    def __init__(self, author, state: WizardState):
        super().__init__(author)
        self.state = state
        self.toggles: list[discord.ui.Button] = []
        self.modes: list[tuple[discord.ui.Button, object]] = []

        # permission toggles: rows 0-2
        for i, (label, attr) in enumerate(PERMS):
            b = discord.ui.Button(row=i // 5)
            b.attr, b.base = attr, label
            b.callback = self._make_toggle(b)
            self.toggles.append(b)
            self.add_item(b)

        # presets fill the rest of row 2
        for label, emoji, fn in (("No chatting", "\U0001F4AC", self._preset(PRESET_NO_CHAT)),
                                 ("Hide", "\U0001F648", self._preset(PRESET_HIDE)),
                                 ("Clear", "\U0001F9F9", self._preset(set()))):
            b = discord.ui.Button(label=label, emoji=emoji, style=discord.ButtonStyle.primary, row=2)
            b.callback = fn
            self.add_item(b)

        # action (radio style): row 3
        for label, emoji, value in (("Deny", "\u274C", False), ("Allow", "\u2705", True), ("Reset", "\u21A9\uFE0F", None)):
            b = discord.ui.Button(label=label, emoji=emoji, row=3)
            b.callback = self._make_mode(value)
            self.modes.append((b, value))
            self.add_item(b)

        # navigation: row 4
        back = discord.ui.Button(label="Back", emoji="\u2B05\uFE0F", style=discord.ButtonStyle.secondary, row=4)
        back.callback = self._back
        self.add_item(back)
        self.apply_btn = discord.ui.Button(label="Apply", emoji="\U0001F680", style=discord.ButtonStyle.success, row=4)
        self.apply_btn.callback = self._apply
        self.add_item(self.apply_btn)
        self._sync()

    # --- rendering
    def _sync(self):
        s = self.state
        for b in self.toggles:
            on = b.attr in s.perms
            b.label = ("\u2705 " if on else "\u2B1C ") + b.base
            b.style = discord.ButtonStyle.success if on else discord.ButtonStyle.secondary
        styles = {False: discord.ButtonStyle.danger, True: discord.ButtonStyle.success, None: discord.ButtonStyle.primary}
        for b, value in self.modes:
            b.style = styles[value] if s.mode == value else discord.ButtonStyle.secondary
        self.apply_btn.disabled = not s.perms

    def embed(self):
        s = self.state
        colour = {False: RED, True: GREEN, None: BLURPLE}[s.mode]
        action = {False: "\u274C **Deny**  \u2022  these roles will NOT be able to",
                  True: "\u2705 **Allow**  \u2022  these roles will be explicitly allowed to",
                  None: "\u21A9\uFE0F **Reset**  \u2022  back to the default for"}[s.mode]
        e = discord.Embed(
            title="\u2699\uFE0F  Step 2 of 2  \u2022  Choose permissions",
            description="Tick the permissions, pick an action, then press **Apply**.",
            colour=colour)
        e.add_field(name="\U0001F4C1  Channels", value=mentions(s.channels), inline=False)
        e.add_field(name="\U0001F3AD  Roles", value=mentions(s.roles), inline=False)
        perms = "\n".join(f"\u2022 {LABELS[a]}" for _, a in PERMS if a in s.perms) or "*none ticked*"
        e.add_field(name="Result", value=f"{action}:\n{perms}", inline=False)
        e.set_footer(text="\u26A1 Tip: Deny View Channel hides it completely")
        return e

    # --- callbacks
    def _make_toggle(self, button):
        async def cb(interaction: discord.Interaction):
            self.state.perms ^= {button.attr}
            self._sync()
            await interaction.response.edit_message(embed=self.embed(), view=self)
        return cb

    def _make_mode(self, value):
        async def cb(interaction: discord.Interaction):
            self.state.mode = value
            self._sync()
            await interaction.response.edit_message(embed=self.embed(), view=self)
        return cb

    def _preset(self, perms):
        async def cb(interaction: discord.Interaction):
            self.state.perms = set(perms)
            if perms:
                self.state.mode = False
            self._sync()
            await interaction.response.edit_message(embed=self.embed(), view=self)
        return cb

    async def _back(self, interaction: discord.Interaction):
        view = TargetView(self.author, self.state)
        await interaction.response.edit_message(embed=view.embed(), view=view)

    async def _apply(self, interaction: discord.Interaction):
        s = self.state
        if not s.perms:
            return await interaction.response.send_message("Tick at least one permission first.", ephemeral=True)
        total = len(s.channels) * len(s.roles)
        await interaction.response.edit_message(
            embed=discord.Embed(title="\u23F3  Applying\u2026", colour=GOLD,
                                description=f"Updating **{total}** permission overwrite(s). Please wait."),
            view=None)
        ok, failed = 0, []
        for ch in s.channels:
            for role in s.roles:
                try:
                    ow = ch.overwrites_for(role)
                    for attr in s.perms:
                        setattr(ow, attr, s.mode)
                    await ch.set_permissions(role, overwrite=None if ow.is_empty() else ow,
                                             reason=f"Control Center - {interaction.user}")
                    ok += 1
                    await asyncio.sleep(0.25)
                except discord.HTTPException as e:
                    failed.append(f"{ch.name} / {role.name}: {e.text}")

        mode_txt = {False: "Denied", True: "Allowed", None: "Reset"}[s.mode]
        e = discord.Embed(title="\u2705  All done" if not failed else "\u26A0\uFE0F  Finished with errors",
                          colour=GREEN if not failed else GOLD)
        e.add_field(name="Action", value=mode_txt, inline=True)
        e.add_field(name="Updated", value=f"{ok} / {total}", inline=True)
        e.add_field(name="Permissions", value="\n".join(f"\u2022 {LABELS[a]}" for _, a in PERMS if a in s.perms), inline=False)
        e.add_field(name="Channels", value=mentions(s.channels), inline=False)
        e.add_field(name="Roles", value=mentions(s.roles), inline=False)
        if failed:
            e.add_field(name="Errors", value="\n".join(failed[:8])[:1000], inline=False)
            e.set_footer(text="Make sure the bot has Administrator and its role is high enough.")
        await interaction.edit_original_response(embed=e, view=ResultView(self.author))


class ResultView(OwnedView):
    @discord.ui.button(label="Back to panel", emoji="\U0001F3E0", style=discord.ButtonStyle.primary)
    async def home(self, interaction: discord.Interaction, button: discord.ui.Button):
        await go_panel(interaction)


# ============================================================== commands & events
@bot.tree.command(name="panel", description="Open the Role & Permission Control Center")
@app_commands.guild_only()
@app_commands.default_permissions(administrator=True)
@app_commands.checks.has_permissions(administrator=True)
async def panel(interaction: discord.Interaction):
    await interaction.response.send_message(
        embed=panel_embed(interaction.guild), view=PanelView(interaction.user), ephemeral=True)


@bot.tree.error
async def on_tree_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.MissingPermissions):
        msg = "You need **Administrator** to use this."
    else:
        msg = f"Something went wrong: {error}"
    if interaction.response.is_done():
        await interaction.followup.send(msg, ephemeral=True)
    else:
        await interaction.response.send_message(msg, ephemeral=True)


@bot.event
async def on_guild_role_create(role: discord.Role):
    """Every new role automatically shows its members separately."""
    if not role.hoist and not role.managed:
        try:
            await role.edit(hoist=True, reason="Auto: display role members separately")
        except discord.HTTPException:
            pass


async def sync_guild(guild: discord.Guild):
    try:
        bot.tree.copy_global_to(guild=guild)
        await bot.tree.sync(guild=guild)  # instant, no waiting for global sync
    except discord.HTTPException as e:
        print(f"Could not sync commands in {guild.name}: {e}")


_synced = False


@bot.event
async def on_ready():
    global _synced
    if not _synced:
        _synced = True
        for g in bot.guilds:
            await sync_guild(g)
            if not g.me.guild_permissions.administrator:
                print(f"[!] Bot lacks Administrator in '{g.name}'. Re-invite it with the link below.")
    print(f"\nOnline as {bot.user}  -  type /panel in your server")
    print("Invite link (Administrator):")
    print(f"https://discord.com/oauth2/authorize?client_id={bot.user.id}&scope=bot%20applications.commands&permissions=8\n")


@bot.event
async def on_guild_join(guild: discord.Guild):
    await sync_guild(guild)


def get_token() -> str:
    token = os.getenv("DISCORD_TOKEN")
    if token:
        return token.strip()
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "token.txt")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return f.read().strip()
    return input("Paste your bot token and press Enter: ").strip()


if __name__ == "__main__":
    try:
        bot.run(get_token())
    except discord.LoginFailure:
        input("That token is invalid. Reset it in the Discord Developer Portal, then run again. Press Enter to close.")
