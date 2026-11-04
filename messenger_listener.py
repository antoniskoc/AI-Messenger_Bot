
from fbchat_muqit import Client, EventType, Message, ThreadType
from ai_generator import generate_ai_roast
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
    print("[RECAP DEBUG] Inspecting Facebook response...")

    print(f"[RECAP DEBUG] Response type: {type(payload).__name__}")

    first = payload[0] if isinstance(payload, list) and payload else payload

    if isinstance(payload, list):
        print(f"[RECAP DEBUG] Response items: {len(payload)}")

    print(f"[RECAP DEBUG] First item type: {type(first).__name__}")

    if isinstance(first, dict):
        print(f"[RECAP DEBUG] Top-level keys: {list(first.keys())}")

        thread = first.get("message_thread")
        print(f"[RECAP DEBUG] Thread type: {type(thread).__name__}")

        if isinstance(thread, dict):
            print(f"[RECAP DEBUG] Thread keys: {list(thread.keys())}")

            messages = thread.get("messages")

            if isinstance(messages, dict):
                print(f"[RECAP DEBUG] Messages keys: {list(messages.keys())}")

                nodes = messages.get("nodes")

                if isinstance(nodes, list):
                    print(f"[RECAP DEBUG] Message count: {len(nodes)}")

                    if nodes and isinstance(nodes[0], dict):
                        print(
                            f"[RECAP DEBUG] Message fields: "
                            f"{list(nodes[0].keys())}"
                        )

    try:
        return _original_thread_parser(payload)

    except Exception as error:
        print(
            f"[RECAP PARSER ERROR] "
            f"{type(error).__name__}: {error}"
        )
        raise


client._parser.parse_thread_message = debug_thread_parser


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
    
    if text.casefold() == "!recap":
        print("[RECAP] command detected!")
        try: 
            messages = await client.fetch_thread_messages(
                thread_id=str(message.thread_id),
                message_limit=100
            )# message limit = 100 for now lets try 100 messages recapped
            print( f"[RECAP] fetched {len(messages or [])} messages"
            )
        except Exception as error:
            print(f"[RECAP ERROR] {type(error).__name__}: {error}"
            )
            
            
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
        
    
    
    
    
    
    

    