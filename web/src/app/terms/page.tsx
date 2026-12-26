import type { Metadata } from 'next';
import Link from 'next/link';
import { CONTACT, LegalPage } from '@/components/legal/LegalPage';

export const metadata: Metadata = { title: 'Terms · Wander', description: 'The rules for using Wander, in plain words.' };

export default function TermsPage() {
  return (
    <LegalPage title="Terms of Use" intro="By creating an account you agree to these terms. They’re written to be read - if anything is unclear, write to us.">
      <section>
        <h2>Who can use Wander</h2>
        <p>You must be 18 or older and give true details about yourself. You’re responsible for what happens on your account, so keep your password to yourself and use Settings → Sign out everywhere if you think someone else got in.</p>
      </section>
      <section>
        <h2>Plans are suggestions, not bookings</h2>
        <ul>
          <li>Ava’s plans, prices and opening hours are estimates made with AI and public data. They can be wrong or out of date. Check prices, timings and availability before you rely on them, especially for bookings and travel.</li>
          <li>Wander doesn’t sell tickets, rooms or rides. Links to Booking.com, Uber, IRCTC and others take you to those services, under their own terms.</li>
          <li>Weather, safety and local information are general guidance, not professional advice.</li>
        </ul>
      </section>
      <section>
        <h2>Your content</h2>
        <p>You own what you post. By posting, you let Wander store it and show it to the people your settings allow, for as long as it’s up. Only post photos and videos you have the right to share, and ask before posting other people.</p>
      </section>
      <section>
        <h2>Community rules</h2>
        <p>Wander is for travellers to help and enjoy each other. Don’t:</p>
        <ul>
          <li>harass, threaten, stalk or bully anyone, or share someone’s private details;</li>
          <li>post hate, sexual content, violence, or anything illegal;</li>
          <li>spam, scam, sell, or pretend to be someone else;</li>
          <li>use Wander to arrange anything unsafe or unlawful, or try to break or overload the service.</li>
        </ul>
        <p>Meeting people from the internet carries risk: meet in public places, tell someone where you’re going, and trust your instincts. Report anything that feels wrong - from any post, profile or chat menu.</p>
      </section>
      <section>
        <h2>Moderation</h2>
        <p>We review reports. We may hide content or suspend accounts that break these rules, and we’ll tell you why when we suspend an account. If you think we got it wrong, write to us.</p>
      </section>
      <section>
        <h2>Fair use</h2>
        <p>AI features have daily limits so the service stays free and available for everyone.</p>
      </section>
      <section>
        <h2>Liability</h2>
        <p>Wander is provided as it is. To the extent the law allows, we aren’t responsible for losses from relying on a plan, from third-party services, or from other users’ actions. Nothing here limits rights you have under Indian consumer law.</p>
      </section>
      <section>
        <h2>Changes, ending, and law</h2>
        <p>You can stop using Wander and delete your account at any time. We may update these terms and will tell you in the app before important changes apply. These terms are governed by the laws of India. Questions: <strong>{CONTACT}</strong>. See also the <Link href="/privacy" className="font-medium text-ink underline underline-offset-2">Privacy Policy</Link>.</p>
      </section>
    </LegalPage>
  );
}
