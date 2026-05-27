import discord
from discord.ext import commands
import os
from datetime import datetime
import json
import threading
from flask import Flask

# Initialize bot
intents = discord.Intents.all()
bot = commands.Bot(command_prefix="L!", intents=intents)

# Ticket configuration
TICKET_CATEGORY_ID = 1508180911362015303
MM_PANEL_ROLE_IDS = [1508725773802934344, 1508183416565141728]
SUPPORT_PANEL_ROLE_IDS = [1508725773802934344, 1508987494975143977]
TICKET_OWNER_ID = 1508183416565141728
TRANSCRIPT_CHANNEL_ID = 1508180908224544851

# Auto responders
AUTO_RESPONSES_FILE = "auto_responses.json"
REACTION_ROLES_FILE = "reaction_roles.json"
STICKY_MESSAGES_FILE = "sticky_messages.json"

def load_responses():
    if os.path.exists(AUTO_RESPONSES_FILE):
        with open(AUTO_RESPONSES_FILE, "r") as f:
            return json.load(f)
    return {}

def save_responses(responses):
    with open(AUTO_RESPONSES_FILE, "w") as f:
        json.dump(responses, f, indent=2)

def load_reaction_roles():
    if os.path.exists(REACTION_ROLES_FILE):
        with open(REACTION_ROLES_FILE, "r") as f:
            return json.load(f)
    return {}

def save_reaction_roles(roles):
    with open(REACTION_ROLES_FILE, "w") as f:
        json.dump(roles, f, indent=2)

def load_sticky_messages():
    if os.path.exists(STICKY_MESSAGES_FILE):
        with open(STICKY_MESSAGES_FILE, "r") as f:
            return json.load(f)
    return {}

def save_sticky_messages(messages):
    with open(STICKY_MESSAGES_FILE, "w") as f:
        json.dump(messages, f, indent=2)

auto_responses = load_responses()
reaction_roles = load_reaction_roles()
sticky_messages = load_sticky_messages()

async def build_role_mention_text(guild: discord.Guild, role_ids: list[int]) -> tuple[str, list[discord.Role]]:
    mention_text = []
    restored_roles = []
    bot_member = guild.me

    for role_id in role_ids:
        role = guild.get_role(role_id)
        if not role:
            continue

        if not role.mentionable:
            try:
                if bot_member and bot_member.guild_permissions.manage_roles and role.position < bot_member.top_role.position:
                    await role.edit(mentionable=True, reason="Temporary mention for ticket ping")
                    restored_roles.append(role)
            except Exception:
                pass

        mention_text.append(role.mention)

    return " ".join(mention_text), restored_roles

class MMTradeModal(discord.ui.Modal, title="Request MM"):
    your_side = discord.ui.TextInput(label="What's your side of the trade?", style=discord.TextStyle.short)
    their_side = discord.ui.TextInput(label="What's their side of the trade?", style=discord.TextStyle.short)
    user_id = discord.ui.TextInput(label="Their user ID or username", style=discord.TextStyle.short)
    tip = discord.ui.TextInput(label="Is there a tip?", style=discord.TextStyle.short, required=False)

    async def on_submit(self, interaction: discord.Interaction):
        guild = interaction.guild
        category = guild.get_channel(TICKET_CATEGORY_ID)
        
        ticket_count = sum(1 for ch in guild.channels if ch.name.startswith("ticket-"))
        ticket_name = f"ticket-{ticket_count + 1}"
        
        # Try to find the user from ID or username
        other_user = None
        try:
            # Try as ID first
            other_user = await interaction.client.fetch_user(int(self.user_id.value))
        except ValueError:
            # Not an ID, try as username
            for user in guild.members:
                if user.name.lower() == self.user_id.value.lower():
                    other_user = user
                    break
        
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(read_messages=False),
            interaction.user: discord.PermissionOverwrite(read_messages=True, send_messages=True),
        }
        
        # Add the other user if found
        if other_user:
            overwrites[other_user] = discord.PermissionOverwrite(read_messages=True, send_messages=True)
        
        # Add MM panel roles only
        for role_id in MM_PANEL_ROLE_IDS:
            role = guild.get_role(role_id)
            if role:
                overwrites[role] = discord.PermissionOverwrite(read_messages=True, send_messages=True)
        
        ticket_channel = await guild.create_text_channel(
            ticket_name,
            category=category,
            overwrites=overwrites
        )
        
        embed = discord.Embed(
            title="MM Trade Request",
            color=discord.Color.purple(),
            timestamp=datetime.now()
        )
        embed.add_field(name="Your Side", value=self.your_side.value, inline=False)
        embed.add_field(name="Their Side", value=self.their_side.value, inline=False)
        embed.add_field(name="Trader", value=self.user_id.value, inline=False)
        embed.add_field(name="Tip", value=self.tip.value if self.tip.value else "No tip", inline=False)
        embed.add_field(name="Requested By", value=interaction.user.mention, inline=False)
        
        mention, restored_roles = await build_role_mention_text(guild, MM_PANEL_ROLE_IDS)
        mention = f"<@1332020023870619841> {mention}"
        allowed_mentions = discord.AllowedMentions(roles=True, users=True, everyone=False)
        
        await ticket_channel.send(mention, embed=embed, view=CloseButtons(), allowed_mentions=allowed_mentions)
        for role in restored_roles:
            try:
                await role.edit(mentionable=False, reason="Restore mentionable after ticket ping")
            except Exception:
                pass
        await interaction.response.send_message(f"✅ MM request created: {ticket_channel.mention}", ephemeral=True)

class ProblemModal(discord.ui.Modal, title="Support Request"):
    problem = discord.ui.TextInput(label="Describe your problem", style=discord.TextStyle.paragraph)

    async def on_submit(self, interaction: discord.Interaction):
        guild = interaction.guild
        category = guild.get_channel(TICKET_CATEGORY_ID)
        
        ticket_count = sum(1 for ch in guild.channels if ch.name.startswith("ticket-"))
        ticket_name = f"ticket-{ticket_count + 1}"
        
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(read_messages=False),
            interaction.user: discord.PermissionOverwrite(read_messages=True, send_messages=True),
        }
        
        # Add support panel roles only
        for role_id in SUPPORT_PANEL_ROLE_IDS:
            role = guild.get_role(role_id)
            if role:
                overwrites[role] = discord.PermissionOverwrite(read_messages=True, send_messages=True)
        
        ticket_channel = await guild.create_text_channel(
            ticket_name,
            category=category,
            overwrites=overwrites
        )
        
        embed = discord.Embed(
            title="Support Ticket",
            description=f"Thank you {interaction.user.mention} for reporting a problem!",
            color=discord.Color.purple(),
            timestamp=datetime.now()
        )
        embed.add_field(name="Problem", value=self.problem.value, inline=False)
        embed.add_field(name="Reported By", value=interaction.user.mention, inline=False)
        
        mention, restored_roles = await build_role_mention_text(guild, SUPPORT_PANEL_ROLE_IDS)
        mention = f"<@1332020023870619841> {mention}"
        allowed_mentions = discord.AllowedMentions(roles=True, users=True, everyone=False)
        
        await ticket_channel.send(mention, embed=embed, view=CloseButtons(), allowed_mentions=allowed_mentions)
        for role in restored_roles:
            try:
                await role.edit(mentionable=False, reason="Restore mentionable after ticket ping")
            except Exception:
                pass
        await interaction.response.send_message(f"✅ Support ticket created: {ticket_channel.mention}", ephemeral=True)

class TicketSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="req mm", value="create_ticket", emoji="📝"),
            discord.SelectOption(label="support panel", value="support_panel", emoji="🆘")
        ]
        super().__init__(placeholder="What do you need?", options=options)

    async def callback(self, interaction: discord.Interaction):
        if self.values[0] == "create_ticket":
            await interaction.response.send_modal(MMTradeModal())
        
        elif self.values[0] == "support_panel":
            await interaction.response.send_modal(ProblemModal())

class TicketButtons(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(TicketSelect())

class CloseButtons(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Close Ticket", style=discord.ButtonStyle.red)
    async def close_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        
        # Get transcript
        messages = []
        async for message in interaction.channel.history(limit=None, oldest_first=True):
            messages.append(message)
        
        transcript_text = ""
        for msg in messages:
            if not msg.author.bot or msg.author.id == interaction.client.user.id:
                timestamp = msg.created_at.strftime("%Y-%m-%d %H:%M:%S")
                transcript_text += f"[{timestamp}] {msg.author.name}: {msg.content}\n"
        
        transcript_channel = interaction.guild.get_channel(TRANSCRIPT_CHANNEL_ID)
        if transcript_channel:
            transcript_filename = f"{interaction.channel.name}_transcript_{int(datetime.now().timestamp())}.txt"
            with open(transcript_filename, "w", encoding="utf-8") as f:
                f.write(transcript_text if transcript_text else "No messages")
            await transcript_channel.send(content=f"Transcript for {interaction.channel.name}", file=discord.File(transcript_filename, filename=transcript_filename))
        
        # Delete the channel
        await interaction.channel.delete()

@bot.event
async def on_raw_reaction_add(payload):
    """Handle reaction role adds"""
    if payload.user_id == bot.user.id:
        return
    
    key = f"{payload.message_id}_{payload.emoji.name if payload.emoji.name else payload.emoji.id}"
    
    if key in reaction_roles:
        guild = bot.get_guild(payload.guild_id)
        role = guild.get_role(int(reaction_roles[key]))
        member = guild.get_member(payload.user_id)
        
        if member and role:
            await member.add_roles(role)

@bot.event
async def on_raw_reaction_remove(payload):
    """Handle reaction role removes"""
    if payload.user_id == bot.user.id:
        return
    
    key = f"{payload.message_id}_{payload.emoji.name if payload.emoji.name else payload.emoji.id}"
    
    if key in reaction_roles:
        guild = bot.get_guild(payload.guild_id)
        role = guild.get_role(int(reaction_roles[key]))
        member = guild.get_member(payload.user_id)
        
        if member and role:
            await member.remove_roles(role)

@bot.event
async def on_message(message):
    # Check for auto responses
    if message.author.bot:
        return
    
    for trigger, response in auto_responses.items():
        if trigger.lower() in message.content.lower():
            await message.channel.send(response)
            break
    
    await bot.process_commands(message)

@bot.command(name="addresponse")
@commands.has_permissions(administrator=True)
async def add_response(ctx, *, details=""):
    """
    Add an auto responder
    Usage: L!addresponse [trigger] | [response]
    Example: L!addresponse hello | Hey there!
    """
    if not details:
        await ctx.send("❌ Usage: `L!addresponse [trigger] | [response]`")
        return
    
    parts = details.split("|", 1)
    if len(parts) != 2:
        await ctx.send("❌ Please use: `L!addresponse [trigger] | [response]`")
        return
    
    trigger = parts[0].strip().lower()
    response = parts[1].strip()
    
    auto_responses[trigger] = response
    save_responses(auto_responses)
    
    embed = discord.Embed(
        title="✅ Auto Responder Added",
        description=f"**Trigger:** {trigger}\n**Response:** {response}",
        color=discord.Color.green()
    )
    await ctx.send(embed=embed)

@bot.command(name="removeresponse")
@commands.has_permissions(administrator=True)
async def remove_response(ctx, *, trigger=""):
    """Remove an auto responder"""
    if not trigger:
        await ctx.send("❌ Usage: `L!removeresponse [trigger]`")
        return
    
    trigger = trigger.lower()
    if trigger in auto_responses:
        del auto_responses[trigger]
        save_responses(auto_responses)
        await ctx.send(f"✅ Removed auto responder for: **{trigger}**")
    else:
        await ctx.send(f"❌ No auto responder found for: **{trigger}**")

@bot.command(name="addreaction")
@commands.has_permissions(administrator=True)
async def add_reaction(ctx, message_id: int, emoji: str, role: discord.Role):
    """
    Add a reaction role
    Usage: L!addreaction [message_id] [emoji] [role]
    Example: L!addreaction 1234567890 🎮 @Gamer
    """
    key = f"{message_id}_{emoji}"
    reaction_roles[key] = str(role.id)
    save_reaction_roles(reaction_roles)
    
    embed = discord.Embed(
        title="✅ Reaction Role Added",
        description=f"**Emoji:** {emoji}\n**Role:** {role.mention}",
        color=discord.Color.green()
    )
    await ctx.send(embed=embed)

@bot.command(name="removereaction")
@commands.has_permissions(administrator=True)
async def remove_reaction(ctx, message_id: int, emoji: str):
    """Remove a reaction role"""
    key = f"{message_id}_{emoji}"
    
    if key in reaction_roles:
        del reaction_roles[key]
        save_reaction_roles(reaction_roles)
        await ctx.send(f"✅ Removed reaction role for: **{emoji}**")
    else:
        await ctx.send(f"❌ No reaction role found for: **{emoji}**")

@bot.command(name="listreactions")
@commands.has_permissions(administrator=True)
async def list_reactions(ctx):
    """List all reaction roles"""
    if not reaction_roles:
        await ctx.send("❌ No reaction roles set up yet!")
        return
    
    embed = discord.Embed(
        title="Reaction Roles",
        color=discord.Color.purple()
    )
    
    for key, role_id in reaction_roles.items():
        msg_id, emoji = key.split("_", 1)
        role = ctx.guild.get_role(int(role_id))
        embed.add_field(
            name=f"{emoji}",
            value=f"Message ID: {msg_id}\nRole: {role.mention if role else 'Unknown'}",
            inline=False
        )
    
    await ctx.send(embed=embed)

@bot.command(name="addsticky")
@commands.has_permissions(administrator=True)
async def add_sticky(ctx, channel: discord.TextChannel, *, message=""):
    """
    Add a sticky message to a channel
    Usage: L!addsticky [channel] [message]
    Example: L!addsticky #rules Welcome to our server!
    """
    if not message:
        await ctx.send("❌ Please provide a message!")
        return
    
    sticky_messages[str(channel.id)] = message
    save_sticky_messages(sticky_messages)
    
    embed = discord.Embed(
        title="✅ Sticky Message Added",
        description=f"**Channel:** {channel.mention}\n**Message:** {message}",
        color=discord.Color.green()
    )
    await ctx.send(embed=embed)
    await channel.send(message)

@bot.command(name="removesticky")
@commands.has_permissions(administrator=True)
async def remove_sticky(ctx, channel: discord.TextChannel):
    """Remove a sticky message from a channel"""
    if str(channel.id) in sticky_messages:
        del sticky_messages[str(channel.id)]
        save_sticky_messages(sticky_messages)
        await ctx.send(f"✅ Removed sticky message from {channel.mention}")
    else:
        await ctx.send(f"❌ No sticky message found in {channel.mention}")

@bot.command(name="liststicky")
@commands.has_permissions(administrator=True)
async def list_sticky(ctx):
    """List all sticky messages"""
    if not sticky_messages:
        await ctx.send("❌ No sticky messages set up yet!")
        return
    
    embed = discord.Embed(
        title="Sticky Messages",
        color=discord.Color.purple()
    )
    
    for channel_id, message in sticky_messages.items():
        channel = ctx.guild.get_channel(int(channel_id))
        embed.add_field(
            name=f"Channel: {channel.mention if channel else 'Unknown'}",
            value=f"Message: {message}",
            inline=False
        )
    
    await ctx.send(embed=embed)

@bot.command(name="listresponses")
@commands.has_permissions(administrator=True)
async def list_responses(ctx):
    """List all auto responders"""
    if not auto_responses:
        await ctx.send("❌ No auto responders set up yet!")
        return
    
    embed = discord.Embed(
        title="Auto Responders",
        color=discord.Color.purple()
    )
    
    for trigger, response in auto_responses.items():
        embed.add_field(
            name=f"Trigger: {trigger}",
            value=f"Response: {response}",
            inline=False
        )
    
    await ctx.send(embed=embed)

@bot.command(name="setup_tickets")
@commands.has_permissions(administrator=True)
async def setup_tickets(ctx):
    embed = discord.Embed(
        title="support and req mm",
        description="open ticket here for support or to request a mm",
        color=discord.Color.purple()
    )
    embed.add_field(name="📝 req mm", value="Create a ticket to request an MM", inline=False)
    embed.add_field(name="🆘 support panel", value="Report a problem or get help", inline=False)
    embed.set_footer(text="Select an option from the dropdown below")
    await ctx.send(embed=embed, view=TicketButtons())
    await ctx.send("✅ Ticket system ready!")

@bot.command(name="customsetup")
@commands.has_permissions(administrator=True)
async def customsetup(ctx, *, details=""):
    """
    Usage: L!customsetup [title] | [description] | [image_url]
    Example: L!customsetup my tickets | click below | https://example.com/image.png
    Leave image_url empty if you don't want one
    """
    if not details:
        await ctx.send("❌ Usage: `L!customsetup [title] | [description] | [image_url (optional)]`\n\nExample: `L!customsetup Support Tickets | Click below to get help | https://example.com/image.png`")
        return
    
    parts = details.split("|")
    
    if len(parts) < 2:
        await ctx.send("❌ Please provide at least a title and description separated by `|`")
        return
    
    title = parts[0].strip()
    description = parts[1].strip()
    image_url = parts[2].strip() if len(parts) > 2 else None
    
    embed = discord.Embed(
        title=title,
        description=description,
        color=discord.Color.purple()
    )
    embed.add_field(name="📝 req mm", value="Create a ticket to request an MM", inline=False)
    embed.add_field(name="🆘 support panel", value="Report a problem or get help", inline=False)
    embed.set_footer(text="Select an option from the dropdown below")
    
    if image_url:
        embed.set_image(url=image_url)
    
    await ctx.send(embed=embed, view=TicketButtons())
    await ctx.send("✅ Custom ticket system set up!")

# Start a small keep-alive web server for Render
app = Flask(__name__)

@app.route("/")
def home():
    return "Bot is alive!"

def run_web_server():
    app.run(host="0.0.0.0", port=10000)

threading.Thread(target=run_web_server, daemon=True).start()

TOKEN = os.getenv('DISCORD_TOKEN')
bot.run(TOKEN)



