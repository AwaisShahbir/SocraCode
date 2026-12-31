# Children under 12 travel free. Counts the free tickets.

ages = [8, 15, 11, 30, 42]
free_tickets = 0

for age in ages:
    if age > 12:
        free_tickets = free_tickets + 1

print("Travellers:", len(ages))
print("Free tickets:", free_tickets)
