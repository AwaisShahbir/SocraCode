# Works out what a group pays for cinema tickets.
# Groups of 10 or more people pay 20 less.

def price_for_group(people, ticket_price):
    price = people * ticket_price
    if people >= 10:
        price = price - 20
    return price


friends = 12
group_price = price_for_group(friends, 8)
print("People:", friends)
print("To pay:", groupe_price)
