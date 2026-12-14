package dev.stone.photorotator;

public final class UpdatePolicyTest {
    private static void require(boolean value) {
        if (!value) throw new AssertionError();
    }
    public static void main(String[] args) {
        // Same public version may have higher code; policy only receives codes.
        require(UpdatePolicy.shouldOffer(6, 5, 30, 35, false, -1));
        require(!UpdatePolicy.shouldOffer(5, 5, 30, 35, true, -1));
        require(!UpdatePolicy.shouldOffer(4, 5, 30, 35, true, -1));
        require(!UpdatePolicy.shouldOffer(6, 5, 36, 35, true, -1));
        require(!UpdatePolicy.shouldOffer(6, 5, 30, 35, false, 6));
        require(UpdatePolicy.shouldOffer(6, 5, 30, 35, true, 6));
        require(UpdatePolicy.shouldOffer(7, 5, 30, 35, false, 6));
        long day = 86400000L;
        require(UpdatePolicy.automaticDue(day, 0));
        require(!UpdatePolicy.automaticDue(day, day));
        require(!UpdatePolicy.automaticDue(day * 2 - 1, day));
        require(UpdatePolicy.automaticDue(day * 2, day));
        require(UpdatePolicy.automaticDue(day, day * 2));
        System.out.println("Update policy: 12 scenarios passed");
    }
}
