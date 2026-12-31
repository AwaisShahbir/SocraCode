// Works out how many points a player has.
// A win gives 3 points and a draw gives 1 point.
#include <iostream>
#include <string>
using namespace std;

int points(int wins, int draws) {
    int result = wins * 3 + draws;
    return result;
}

int main() {
    string player = "Sara";
    cout << "Player: " << player << endl;
    cout << "Points: " << points(4, 2) << endl;
    return 0;
}
