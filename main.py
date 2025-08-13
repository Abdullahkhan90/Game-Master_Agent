import os
import random
import chainlit as cl
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
API_KEY = os.getenv("GOOGLE_API_KEY")
if not API_KEY:
    raise ValueError("⚠ GOOGLE_API_KEY not found in .env file!")

client = OpenAI(
    api_key=API_KEY,
    base_url="https://generativelanguage.googleapis.com/v1beta/openai/"
)

def roll_dice(sides: int = 6) -> int:
    return random.randint(1, sides)

def generate_event(location: str) -> str:
    pool = {
        "Mysterious Forest": [
            "fireflies form a glowing map in the air",
            "a mossy stone pulses with faint light",
            "branches rustle—something unseen moves nearby"
        ],
        "Crystal River": [
            "a silver fish speaks a riddle before diving",
            "footprints appear and vanish at the riverbank",
            "a drifting boat carries a sealed bottle"
        ]
    }
    return random.choice(pool.get(location, ["nothing unusual happens"]))

game_state = {
    "started": False,
    "phase": "narration",
    "character_name": None,
    "location": "Mysterious Forest",
    "hp": 20,
    "inventory": [],
    "monster": None,
    "turn_count": 0,
    "max_turns": 3,
    "game_over": False
}

def narrator_agent(user_input: str) -> str:
    low = user_input.lower()

    if "east" in low and game_state["location"] != "Crystal River":
        game_state["location"] = "Crystal River"
    elif game_state["location"] != "Crystal River":
        game_state["location"] = "Mysterious Forest"

    game_state["turn_count"] += 1

    if game_state["turn_count"] == game_state["max_turns"]:
        game_state["phase"] = "combat"
        m = {"name": "River Serpent", "hp": 12, "ac": 12}
        game_state["monster"] = m
        event = generate_event(game_state["location"])
        prompt = (
            f"Player {game_state['character_name']} is at {game_state['location']}."
            f" Event: {event}. Suddenly the {m['name']} appears for the final battle!"
            " Keep it short (<100 words) and give 2-3 choices."
        )
    else:
        event = generate_event(game_state["location"])
        prompt = (
            f"Player {game_state['character_name']} (HP {game_state['hp']}) is at {game_state['location']}."
            f" Event: {event}. Offer 2-3 simple choices."
        )

    resp = client.chat.completions.create(
        model="gemini-1.5-flash",
        messages=[
            {"role": "system", "content": "Be a concise RPG game master, vivid but under 100 words."},
            {"role": "user", "content": prompt}
        ]
    )
    return resp.choices[0].message.content

def monster_agent(user_input: str) -> str:
    m = game_state["monster"]
    if not m:
        game_state["phase"] = "narration"
        return "No monster is here."

    log = []
    act = user_input.lower()

    if "attack" in act:
        atk = roll_dice(20)
        if atk >= m["ac"]:
            dmg = roll_dice(8)
            m["hp"] -= dmg
            log.append(f"🎯 You hit the {m['name']} for {dmg} damage! (HP left: {max(m['hp'],0)})")
        else:
            log.append("😬 Your attack misses!")
    elif "defend" in act:
        log.append("🛡️ You defend against the next attack.")
    elif "use" in act and "potion" in act:
        if "Healing Potion" in game_state["inventory"]:
            heal = roll_dice(6) + 2
            game_state["hp"] += heal
            game_state["inventory"].remove("Healing Potion")
            log.append(f"🧪 You heal {heal} HP. (HP: {game_state['hp']})")
        else:
            log.append("You have no potion!")
    else:
        log.append("You hesitate...")

    if m["hp"] <= 0:
        game_state["phase"] = "loot"
        return "\n".join(log) + f"\n🏆 You defeated the {m['name']}!"

    mon_atk = roll_dice(20)
    if mon_atk >= 11:
        dmg = roll_dice(6)
        game_state["hp"] -= dmg
        log.append(f"💥 {m['name']} hits you for {dmg} damage! (HP: {game_state['hp']})")
    else:
        log.append(f"🌀 {m['name']} misses!")

    if game_state["hp"] <= 0:
        game_state["hp"] = 1
        game_state["phase"] = "narration"
        game_state["monster"] = None
        log.append("❗ You faint but wake up later with 1 HP.")
        return "\n".join(log)

    log.append("Your move: Attack • Defend • Use Potion")
    return "\n".join(log)

def item_agent() -> str:
    roll = roll_dice(20)
    if roll >= 18:
        item = "Crystal Blade"
    elif roll >= 12:
        item = "Healing Potion"
    else:
        item = "Handful of Coins"

    game_state["inventory"].append(item)
    game_state["monster"] = None
    game_state["game_over"] = True

    prompt = (
        f"Player finds **{item}** after final battle. HP: {game_state['hp']}."
        " Describe briefly (<70 words) and end the adventure with a victory message."
    )
    resp = client.chat.completions.create(
        model="gemini-1.5-flash",
        messages=[
            {"role": "system", "content": "Be a short loot narrator for the game's ending."},
            {"role": "user", "content": prompt}
        ]
    )
    return resp.choices[0].message.content

@cl.on_chat_start
async def chat_start():
    await cl.Message(
        content="🎮 **Welcome to Abdullah's Game Master Agent : River of Secrets!**\nWhat's your hero's name?"
    ).send()

@cl.on_message
async def on_message(message: cl.Message):
    if game_state["game_over"]:
        await cl.Message(content="🏁 The adventure has ended. Restart to play again!").send()
        return

    user_input = message.content.strip()

    if not game_state["started"]:
        game_state["character_name"] = user_input
        game_state["started"] = True
        game_state["phase"] = "narration"
        await cl.Message(
            content=(
                f"🛡️ Welcome, **{game_state['character_name']}**!\n"
                f"You are in {game_state['location']}.\n"
                "Path: Go East to the Crystal River 🌊."
            )
        ).send()
        return
    if game_state["phase"] == "narration":
        text = narrator_agent(user_input)
    elif game_state["phase"] == "combat":
        text = monster_agent(user_input)
        if game_state["phase"] == "loot":
            loot_text = item_agent()
            text += "\n\n" + loot_text
    else:
        text = narrator_agent(user_input)

    await cl.Message(content=text).send()
