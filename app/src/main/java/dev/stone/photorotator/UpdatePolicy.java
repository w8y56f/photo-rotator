package dev.stone.photorotator;

/** Version names deliberately do not participate in update ordering. */
final class UpdatePolicy {
    static boolean automaticDue(long now, long last) {
        return last <= 0 || now < last || now - last >= 24L * 60 * 60 * 1000;
    }

    static boolean shouldOffer(long remote, long installed, int minSdk, int sdk,
                               boolean manual, long skipped) {
        return remote > installed && minSdk <= sdk && (manual || skipped != remote);
    }
}
