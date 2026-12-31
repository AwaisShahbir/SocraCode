// Children under 12 travel free. Counts the free tickets.
#include <iostream>
#include <vector>
using namespace std;

int main() {
    vector<int> ages = {8, 15, 11, 30, 42};
    int freeTickets = 0;

    for (int age : ages) {
        if (age > 12) {
            freeTickets = freeTickets + 1;
        }
    }

    cout << "Travellers: " << ages.size() << endl;
    cout << "Free tickets: " << freeTickets << endl;
    return 0;
}
