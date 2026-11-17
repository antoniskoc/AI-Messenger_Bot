
from fbchat_muqit import Client, EventType, Message, ThreadType
from ai_generator import generate_ai_roast
from recap_generator import generate_recap  # NEW
import traceback  # NEW
import time 
import os
import asyncio  # NEW: D&D history polling
from list_manager import create_list, format_list, join_list, leave_list, delete_list, reset_list, group_lists, list_all_lists, show_list
from dotenv import load_dotenv


load_dotenv()
TARGET_THREAD_ID = os.getenv("TARGET_THREAD_ID")
TARGET_USER_ID = os.getenv("TARGET_USER_ID")

# DEBUG - check which IDs the bot actually loaded
print(f"[CONFIG] Target group: {TARGET_THREAD_ID!r}")
print(f"[CONFIG] Target user: {TARGET_USER_ID!r}")




if not TARGET_THREAD_ID:
    raise RuntimeError ( " Missing TARGET_THREAD_ID in .env")

if not TARGET_USER_ID:
    raise RuntimeError ( " Missing TARGET_USER_ID in .env")

#Multiple group setting -(DND group)
DND_THREAD_ID = os.getenv("DND_THREAD_ID")
print(f"[CONFIG] DND Group ID: {DND_THREAD_ID!r}")

GROUP_CONFIG = {
    TARGET_THREAD_ID: {
        "name": "Main Group",
        "recap_style": "normal",
        "roast_target": TARGET_USER_ID
    }
    
    
}
if DND_THREAD_ID:
    GROUP_CONFIG[DND_THREAD_ID] = {
        "name": "DND Group",
        "recap_style": "dnd",
        "roast_target": None
    }
    

DND_POLL_INTERVAL = 30  # NEW: D&D history check interval in seconds
dnd_handled_command_ids = set()  # NEW: Prevent duplicate D&D recaps
dnd_poll_task = None  # NEW: Keep a reference to the polling task
recap_busy_groups = set()  # NEW: Prevent overlapping recaps in one group

COOLDOWN_SECONDS = 30       

last_roast_at = 0.0
is_generating = False





client = Client(cookies_file_path="cookies/session.json")

# TEMPORARY DEBUG: Inspect history response structure
_original_thread_parser = client._parser.parse_thread_message



def debug_thread_parser(payload):
    print("[RECAP DEBUG] Parsing message history...")

    # Get the raw messages returned by Facebook
    raw_messages = payload[0]["message_thread"]["messages"]["nodes"]

    parsed_messages = []
    skipped_messages = 0

    for raw in raw_messages:

        # Ignore unexpected message structures
        if not isinstance(raw, dict):
            skipped_messages += 1
            continue

        message_data = raw.get("message")

        # Some records do not contain a normal message body
        if not isinstance(message_data, dict):
            skipped_messages += 1
            continue

        text = message_data.get("text")

        # Recap only needs non-empty text messages
        if not isinstance(text, str) or not text.strip():
            skipped_messages += 1
            continue

        # Ignore unsent messages
        if raw.get("unsent_timestamp_precise") not in (None, "0", 0):
            skipped_messages += 1
            continue

        sender = raw.get("message_sender") or {}

        sender_id = (
            str(sender.get("id", "unknown"))
            if isinstance(sender, dict)
            else "unknown"
        )

        parsed_messages.append({
            "id": raw.get("message_id"),
            "sender_id": sender_id,
            "text": text,
            "timestamp": raw.get("timestamp_precise")
        })

    print(f"[RECAP DEBUG] Raw messages: {len(raw_messages)}")
    print(f"[RECAP DEBUG] Parsed text messages: {len(parsed_messages)}")
    print(f"[RECAP DEBUG] Skipped: {skipped_messages}")

    return parsed_messages


async def get_group_names(thread_id):
    thread_info = await client.fetch_thread_info([thread_id])

    if not thread_info:
        return {}

    thread = thread_info[0]

    # Get Facebook names
    names = {
        str(user.id): (user.first_name or user.name)
        for user in thread.all_participants
        if user.first_name or user.name
    }

    # Prefer Messenger nicknames when available
    for user_id, nickname in (thread.participants_nickname or {}).items():
        if isinstance(nickname, str) and nickname.strip():
            names[str(user_id)] = nickname.strip()

    return names



# NEW: Shared recap implementation for both groups.
async def handle_recap(thread_id, group_config):
    if thread_id in recap_busy_groups:
        print(f"[RECAP] Already generating for {group_config['name']}; skipping.")
        return

    recap_busy_groups.add(thread_id)
    try:
        print(f"[RECAP] Starting for {group_config['name']} ({thread_id})")
        messages = await client.fetch_thread_messages(
            thread_id=thread_id,
            message_limit=50
        )
        if messages is None:
            print("[RECAP] Failed to fetch history.")
            return
        if not messages:
            print("[RECAP] No messages found.")
            return

        print(f"[RECAP] Fetched {len(messages)} text messages")

        thread_info = await client.fetch_thread_info([thread_id])
        if not thread_info:
            print("[RECAP] Could not fetch group nicknames.")
            return

        thread = thread_info[0]
        participant_names = {
            str(user_id): nickname.strip()
            for user_id, nickname in (thread.participants_nickname or {}).items()
            if isinstance(nickname, str) and nickname.strip()
        }
        print(f"[RECAP] Loaded {len(participant_names)} nicknames")

        summary = await generate_recap(
            messages,
            bot_id=client.uid,
            names=participant_names,
            style=group_config["recap_style"]
        )
        if not summary:
            print("[RECAP] AI returned an empty summary.")
            return

        sent_id = await client.send_message(
            text="📜 RECAP ENIEKA\n\n" + summary,
            thread_id=thread_id
        )
        print(f"[RECAP] Sent message ID: {sent_id}")
    except Exception as error:
        print(f"[RECAP ERROR] {type(error).__name__}: {error}")
        traceback.print_exc()
    finally:
        recap_busy_groups.discard(thread_id)


# NEW: Detect D&D commands via history when live MESSAGE events are missing.
async def poll_dnd_recaps():
    initialized = False
    print("[DND POLL] Started")
    while True:
        try:
            messages = await client.fetch_thread_messages(
                thread_id=DND_THREAD_ID,
                message_limit=50
            )
            if messages is None:
                print("[DND POLL] History fetch failed; retrying next cycle")
            elif messages:
                command_messages = [
                    m for m in messages
                    if m.get("id")
                    and (m.get("text") or "").strip().casefold() == "!recap"
                    and str(m.get("sender_id")) != str(client.uid)
                ]
                current_ids = {str(m["id"]) for m in command_messages}

                if not initialized:
                    # Old !recap messages must never trigger recaps on bot restart.
                    dnd_handled_command_ids.update(current_ids)
                    initialized = True
                    print(f"[DND POLL] Ready; ignored {len(current_ids)} old commands")
                else:
                    fresh = [
                        m for m in command_messages
                        if str(m["id"]) not in dnd_handled_command_ids
                    ]
                    # A burst of commands produces ONE recap, not message spam.
                    dnd_handled_command_ids.update(current_ids)
                    if fresh:
                        print(f"[DND POLL] New !recap detected ({len(fresh)})")
                        await handle_recap(
                            DND_THREAD_ID, GROUP_CONFIG[DND_THREAD_ID]
                        )
        except asyncio.CancelledError:
            raise
        except Exception as error:
            print(f"[DND POLL ERROR] {type(error).__name__}: {error}")
            traceback.print_exc()

        await asyncio.sleep(DND_POLL_INTERVAL)


# CHANGED: Install debug parser AFTER Facebook login
@client.event(EventType.LISTENING)
async def install_recap_debug():
    global _original_thread_parser, dnd_poll_task

    # Save the original parser from the logged-in client
    _original_thread_parser = client._parser.parse_thread_message

    # Replace it with our debugging wrapper
    client._parser.parse_thread_message = debug_thread_parser

    print("[RECAP DEBUG] Parser successfully installed!")

    # NEW: Start D&D command detection after login and parser setup.
    if DND_THREAD_ID and (dnd_poll_task is None or dnd_poll_task.done()):
        dnd_poll_task = asyncio.create_task(poll_dnd_recaps())



@client.event(EventType.MESSAGE)
async def on_message(message: Message):
    global last_roast_at, is_generating
    
    # DEBUG: Verify that Messenger events reach our handler
    print(
        f"[EVENT] Group: {message.thread_id} | "
        f"Sender: {message.sender_id} | "
        f"Type: {message.thread_type} | "
        f"Has text: {bool((message.text or '').strip())}"
    )

    
    
    if message.thread_type != ThreadType.GROUP:
        return

    if str(message.sender_id) == str(client.uid):
        return
    

    print(f"Group ID: {message.thread_id}")
    print(f"Sender ID: {message.sender_id}")
      
    thread_id = str(message.thread_id)
    group_config = GROUP_CONFIG.get(thread_id)
    
    print(f"[GROUP DEBUG] Received thread ID: {thread_id!r}")
    print(f"[GROUP DEBUG] DND thread ID: {DND_THREAD_ID!r}")
    print(f"[GROUP DEBUG] Available groups: {list(GROUP_CONFIG.keys())}")

    if group_config is None:
        print("[GROUP DEBUG] UNKNOWN GROUP - skipping message!")
        return

    print(f"[GROUP] Active group: {group_config['name']}")
    
   
    
    
    text = (message.text or "").strip()
    
    
    parts = text.split()
    
    if parts and parts[0].casefold() == "!lista":
        
        if len(parts)< 3 or not parts[-1].isdigit():
            await client.send_message(
                text="Użycie: !lista nazwa_listy> <maksymalna_liczba_osób>",
                thread_id=message.thread_id
            )
            return
        
        list_name = " ".join(parts[1: -1])
        capacity = int(parts[-1])
        
        result = create_list(thread_id, list_name, capacity)
        
        if result == "created":
            response = format_list(thread_id, list_name)
            
        elif result == "already_exists":
            response = f"Lista '{list_name}' już istnieje!"
        else:
            response = "Nieprawidłowa liczba miejsc!"

        await client.send_message(
            text=response,
            thread_id=thread_id
        )
        return    
    
    
    # LEAVE LIST COMMAND
    if text.casefold().startswith("ja jednak nie "):

        list_name = text[len("ja jednak nie "):].strip()

        if list_name in group_lists.get(thread_id, {}):

            result = leave_list(
                thread_id,
                list_name,
                str(message.sender_id)
            )

            if result == "removed":
                names = await get_group_names(thread_id)
                response = format_list(thread_id, list_name, names)

            elif result == "not_registered":
                response = "Nie jesteś zapisany na tę listę!"

            else:
                return

            await client.send_message(
                text=response,
                thread_id=message.thread_id
            )
            return



    # RESET LIST COMMAND
    if text.casefold().startswith("!reset "):
        list_name = text[len("!reset "):].strip()

        result = reset_list(thread_id, list_name)

        if result == "reset":
            response = format_list(thread_id, list_name)
        else:
            response = f"Lista '{list_name}' nie istnieje!"

        await client.send_message(
            text=response,
            thread_id=message.thread_id
        )
        return
    
    
    # SHOW ALL LISTS COMMAND
    if text.casefold() == "!lists":
        response = list_all_lists(thread_id)

        await client.send_message(
            text=response,
            thread_id=message.thread_id
        )
        return
    
    
    # SHOW SPECIFIC LIST COMMAND
    if parts and parts[0].casefold() == "!show_list":
        list_name = " ".join(parts[1:])

        names = {}
        if list_name in group_lists.get(thread_id, {}):
            names = await get_group_names(thread_id)

        response = show_list(thread_id, list_name, names)

        await client.send_message(
            text=response,
            thread_id=message.thread_id
        )
        return





    # DELETE LIST COMMAND
    if text.casefold().startswith("!delete "):
        list_name = text[len("!delete "):].strip()

        result = delete_list(thread_id, list_name)

        if result == "deleted":
            response = f"🗑️ Lista '{list_name}' została usunięta!"
        else:
            response = f"Lista '{list_name}' nie istnieje!"

        await client.send_message(
            text=response,
            thread_id=message.thread_id
        )
        return

    
    
    
    if text.casefold().startswith("ja ") and not text.casefold().startswith("ja jednak nie "):

        list_name = text[3:].strip()

        if list_name in group_lists.get(thread_id, {}):

            result = join_list(
                thread_id,
                list_name,
                str(message.sender_id)
            )

            if result == "joined":
                names = await get_group_names(thread_id)
                response = format_list(thread_id, list_name, names)

            elif result == "already_joined":
                response = "Jesteś już zapisany na tę listę!"

            elif result == "list_full":
                response = f"Lista '{list_name}' jest pełna!"

            else:
                return

            await client.send_message(
                text=response,
                thread_id=message.thread_id
            )
            return

    
    
    # CHANGED: Both MQTT and D&D polling use the same recap function.
    if text.casefold() == "!recap":
        if thread_id == DND_THREAD_ID and getattr(message, "id", None):
            command_id = str(message.id)
            if command_id in dnd_handled_command_ids:
                return
            dnd_handled_command_ids.add(command_id)

        await handle_recap(thread_id, group_config)
        return

    print(f"Message sender ID: {message.sender_id}")
    roast_target = group_config["roast_target"]
    if roast_target is None:
        return
    
    if str(message.sender_id) != roast_target:
        return

    
    
    text = (message.text or "").strip()
    
    if not text:
        return
    
    if is_generating:
        print("AI is already generating! ")
        return
    
    current_time = time.monotonic()
    
    if current_time - last_roast_at < COOLDOWN_SECONDS:
        print("Cooldown active! Skipping message.")
        return
    is_generating=True
    
    try:
        print("GENERATING AI ROAST")
        
        roast = await generate_ai_roast(text[:500])    
    
        if not roast.strip():
         print("AI returned empty response.")
         return
    
        sent_id = await client.send_message(
         text=roast,
         thread_id=message.thread_id
         )
        print(f"Sent message ID: {sent_id}")
    
    except Exception as error:
        print(f"AI error: {type(error).__name__}")
        return
    finally:
        last_roast_at= time.monotonic()
        is_generating=False
        
    
    
    
    
    
    

    