group_lists = {} # dictionary to store lists 

def create_list(group_id, list_name, capacity):
    if group_id not in group_lists:
     group_lists[group_id] = {}
     
    if capacity < 1:
        return "invalid_capacity"

    if list_name in group_lists[group_id]:
        return "already_exists"

    group_lists[group_id][list_name] = {
        "capacity": capacity,
        "slots": {}
    }
    
    return "created"


def join_list(group_id, list_name, user_id):
    if group_id not in group_lists:
        return "list_not_found"

    if list_name not in group_lists[group_id]:
        return "list_not_found"
    
    current_list = group_lists[group_id][list_name]

    slots = current_list["slots"]
    capacity = current_list["capacity"]
    
    if user_id in slots.values():
        return "already_joined"
    
    for position in range(1, capacity +1):
        if position not in slots:
            slots[position] = user_id
            return "joined"
    return "list_full"    


def leave_list(group_id, list_name, user_id):
    if group_id not in group_lists:
        return "list_not_found"

    if list_name not in group_lists[group_id]:
        return "list_not_found"
    slots = group_lists[group_id][list_name]["slots"]
    
    for position, user in slots.items():
        if user == user_id:
            del slots[position]
            return "removed"
    return "not registered"    



def reset_list(group_id, list_name):
    if group_id not in group_lists:
        return "list_not_found"

    if list_name not in group_lists[group_id]:
        return "list_not_found"

    group_lists[group_id][list_name]["slots"].clear()

    return "reset"



def delete_list(group_id, list_name):
    if group_id not in group_lists:
        return "list_not_found"

    if list_name not in group_lists[group_id]:
        return "list_not_found"

    del group_lists[group_id][list_name]

    return "deleted"



def format_list(group_id, list_name, names=None):
    if group_id not in group_lists:
        return None

    if list_name not in group_lists[group_id]:
        return None

    current_list = group_lists[group_id][list_name]
    slots = current_list["slots"]
    capacity = current_list["capacity"]

    names = names or {}
    occupied = len(slots)

    lines = [
        f"📋 LISTA: {list_name} ({occupied}/{capacity})",
        ""
    ]
    
    for position in range(1, capacity + 1):
        if position in slots:
            user_id = slots[position]
            display_name = names.get(user_id, str(user_id))

            lines.append(f"{position}. {display_name}")
        else:
            lines.append(f"{position}. — wolne —")
    return "\n".join(lines)



def list_all_lists(group_id):
    active_lists = group_lists.get(group_id, {})

    if not active_lists:
        return "Nie ma obecnie żadnych aktywnych list!"

    lines = ["📋 AKTYWNE LISTY", ""]

    for name, list_data in active_lists.items():
        occupied = len(list_data["slots"])
        capacity = list_data["capacity"]

        lines.append(f"• {name} ({occupied}/{capacity})")

    return "\n".join(lines)



def show_list(group_id, list_name, names=None):
    if not list_name:
        return "Użycie: !show_list <nazwa_listy>"

    if list_name not in group_lists.get(group_id, {}):
        return f"Lista '{list_name}' nie istnieje!"

    return format_list(group_id, list_name, names)

