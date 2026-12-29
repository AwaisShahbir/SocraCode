// Children under 12 travel free. Counts the free tickets.
public class Main {
    public static void main(String[] args) {
        int[] ages = {8, 15, 11, 30, 42};
        int freeTickets = 0;

        for (int age : ages) {
            if (age < 12) {
                freeTickets = freeTickets + 1;
            }
        }

        System.out.println("Travellers: " + ages.length);
        System.out.println("Free tickets: " + freeTickets);
    }
}
