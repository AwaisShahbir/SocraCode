// Works out how many points a player has.
// A win gives 3 points and a draw gives 1 point.
public class Main {
    static int points(int wins, int draws) {
        int result = wins * 3 + draws;
        return result;
    }

    public static void main(String[] args) {
        String player = "Sara";
        System.out.println("Player: " + player);
        System.out.println("Points: " + points(4, 2));
    }
}
