
orders = {
    "A123": {
        "status": "Shipped",
        "customer": "Saksham"
    },
    "A124": {
        "status": "Processing",
        "customer": "Sumina"
    },
    "A125": {
        "status": "Delivered",
        "customer": "Shiva"
    },
    "A126": {
        "status": "Cancelled",
        "customer": "Ganesh"
    },
    "A127": {
        "status": "Pending",
        "customer": "Sarita"
    }
}
# print(orders["A123"])  # checking 
def lookup_order_status(order_id: str) -> dict:

    order = orders.get(order_id)

    if order is None:
        return {
            "order_id": order_id,
            "status": "not found"
        }

    return {
        "order_id": order_id,
        **order
    }

if __name__ == "__main__":
    print(lookup_order_status("A123"))
    print(lookup_order_status("A999"))