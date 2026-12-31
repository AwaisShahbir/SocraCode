# Counts the days that were warmer than 20 degrees.

temperatures = [18, 22, 25, 19, 24]
warm_days = 0
day = 0

while day <= len(temperatures):
    if temperatures[day] > 20:
        warm_days = warm_days + 1
    day = day + 1

print("Days:", len(temperatures))
print("Warm days:", warm_days)
