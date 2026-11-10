
from fbchat_muqit import Client, EventType, Message, ThreadType
from ai_generator import generate_ai_roast
from recap_generator import generate_recap  # NEW
import traceback  # NEW
import time 
import os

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




# CHANGED: Install debug parser AFTER Facebook login
@client.event(EventType.LISTENING)
async def install_recap_debug():
    global _original_thread_parser

    # Save the original parser from the logged-in client
    _original_thread_parser = client._parser.parse_thread_message

    # Replace it with our debugging wrapper
    client._parser.parse_thread_message = debug_thread_parser

    print("[RECAP DEBUG] Parser successfully installed!")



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
      
# DEBUG - check why the message passes or fails
    print(
    f"[DEBUG] Group matches: "
    f"{str(message.thread_id) == TARGET_THREAD_ID}"
    )

    print(
    f"[DEBUG] User matches: "
    f"{str(message.sender_id) == TARGET_USER_ID}"
    ) 


    if str(message.thread_id) != TARGET_THREAD_ID:
        return
    
    # Recap Command 
    text = (message.text or "").strip()
    
    
    # Recap Command
    if text.casefold() == "!recap":
        print("[RECAP] Command detected!")

        try:
            # Step 1: Fetch message history
            messages = await client.fetch_thread_messages(
                thread_id=str(message.thread_id),
                message_limit=50
            )

            if messages is None:
                print("[RECAP] Failed to fetch history.")
                return

            if not messages:
                print("[RECAP] No messages found.")
                return

            print(f"[RECAP] Fetched {len(messages)} text messages")

            # Step 2: Generate AI summary
            print("[RECAP] Generating AI summary...")

            
            # DEBUG: Verify the data passed to the recap generator
            print(f"[RECAP DEBUG] Data type: {type(messages).__name__}")

            if messages:
                print(
                    f"[RECAP DEBUG] First item type: "
                    f"{type(messages[0]).__name__}"
                )

                if isinstance(messages[0], dict):
                    print(
                        f"[RECAP DEBUG] Available fields: "
                        f"{list(messages[0].keys())}"
                    )
                    
            thread_info = await client.fetch_thread_info([str(message.thread_id)])
            if not thread_info:
                print("[RECAP] could not fetch group names.")
                return
            
            thread = thread_info[0]
            
            participant_names = {
                str(user_id): nickname.strip()
                for user_id, nickname in (
                    thread.participants_nickname or {}
                ).items()
                if isinstance(nickname, str) and nickname.strip()
            }

            print(f"[RECAP] Loaded {len(participant_names)} nicknames")
            summary = await generate_recap(
                messages,
                bot_id=client.uid,
                names = participant_names
            )

            if not summary:
                print("[RECAP] AI returned an empty summary.")
                return

            # Step 3: Send to Messenger
            sent_id = await client.send_message(
                text="📜 RECAP ENIEKA\n\n" + summary,
                thread_id=message.thread_id
            )

            print(f"[RECAP] Sent message ID: {sent_id}")

        
        except Exception as error:
            print(f"[RECAP ERROR] {type(error).__name__}: {error}")

            # NEW: Show exact file and line where the error occurred
            traceback.print_exc()


        return

        
        
    print(f"Message sender ID: {message.sender_id}")
    if str(message.sender_id) != TARGET_USER_ID:
        return

    print("TARGET USER DETECTED")
    
    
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
        
    
    
    
    
    
    

    