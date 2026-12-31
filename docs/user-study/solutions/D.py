# Works out how many points a player has.
# A win gives 3 points and a draw gives 1 point.

def points(wins, draws):
    result = wins * 3 + draws
    return result


player = "Sara"
print("Player:", player)
print("Points:", points(4, 2))
