import type { Metadata } from 'next';
import Link from 'next/link';
import { CONTACT, LegalPage } from '@/components/legal/LegalPage';

export const metadata: Metadata = { title: 'Privacy Policy · Wander', description: 'What Wander collects, why, who helps us run it, and your rights.' };

export default function PrivacyPage() {
  return (
    <LegalPage title="Privacy Policy" intro="Wander plans trips and connects travellers. This page explains, in plain words, what we collect, why, who helps us run the service, how long we keep things, and the rights you have under India’s Digital Personal Data Protection Act, 2023.">
      <section>
        <h2>What we collect, and why</h2>
        <ul>
          <li><strong>Account:</strong> your email, first name and a scrambled (hashed) version of your password - to sign you in. We can never see your password.</li>
          <li><strong>Trips:</strong> destinations, dates, budget, group size, interests, food preference, the plans we make and the spending you log - because that’s the service.</li>
          <li><strong>Conversations with Ava:</strong> what you type so she can understand and plan your trip.</li>
          <li><strong>Community:</strong> your profile, posts (photos, videos, captions), comments, likes, follows, and messages you send - so other travellers can see what you choose to share, and so your chats work. Location data hidden inside photos (GPS) is removed before anything is saved.</li>
          <li><strong>Your location:</strong> only when you tap “Food near me”, only for that search, and it isn’t stored.</li>
          <li><strong>Usage events:</strong> simple counts of what’s used (for example “a plan was made”), kept in our own database without third-party trackers, to understand what to improve.</li>
        </ul>
      </section>
      <section>
        <h2>Cookies</h2>
        <p>We use one essential cookie to keep you signed in. It can’t be read by scripts on the page and isn’t used for advertising. We don’t use advertising or third-party tracking cookies, so there’s nothing to opt out of.</p>
      </section>
      <section>
        <h2>Who helps us run Wander</h2>
        <p>We share only what each service needs to do its job, never your password, and we don’t sell your data.</p>
        <ul>
          <li><strong>Anthropic (Claude)</strong> - reads your trip details and messages to Ava to write plans and answers.</li>
          <li><strong>Google Places</strong> - receives the place you’re planning for to find real hotels, restaurants and sights.</li>
          <li><strong>Open-Meteo and OpenStreetMap</strong> - receive a destination to show weather and maps.</li>
          <li><strong>Our email provider</strong> - your email address, to send sign-in and password-reset emails.</li>
          <li><strong>Our hosting, database and file storage providers</strong> - keep the data above safely on our behalf.</li>
        </ul>
        <p>Some of these providers process data outside India. We use them under their own data-protection terms.</p>
      </section>
      <section>
        <h2>Who can see what</h2>
        <ul>
          <li>Trips are private to you, unless you create a share link or a trip group.</li>
          <li>Posts are public unless your account is private (then only approved followers see them).</li>
          <li>Messages are visible to the people in that chat. If someone reports a message, our moderators can read that message to act on the report.</li>
        </ul>
      </section>
      <section>
        <h2>How long we keep it</h2>
        <p>We keep your data while your account is open. When you delete your account, your trips, planning chats, posts, comments, likes, follows and the messages you sent are deleted straight away (so your messages also disappear from other people’s chats). Database backups that may still hold a copy are replaced within 14 days.</p>
      </section>
      <section>
        <h2>Your rights</h2>
        <ul>
          <li><strong>See and take your data:</strong> Settings → Download my data gives you everything as a file.</li>
          <li><strong>Correct it:</strong> edit your profile and trips at any time, or write to us.</li>
          <li><strong>Delete it:</strong> Settings → Delete account removes it permanently.</li>
          <li><strong>Withdraw consent:</strong> deleting your account withdraws it; you can stop using any feature at any time.</li>
          <li><strong>Complain:</strong> write to our Grievance Officer below. We reply within 7 days. If you’re not satisfied, you can approach the Data Protection Board of India.</li>
          <li><strong>Nominate someone</strong> to act for you if you can’t, by writing to us.</li>
        </ul>
      </section>
      <section>
        <h2>Age</h2>
        <p>Wander is for people aged 18 and over. We don’t knowingly collect data from children; if you think a child has an account, tell us and we’ll remove it.</p>
      </section>
      <section>
        <h2>Security</h2>
        <p>Connections are encrypted, passwords are hashed, sign-in uses a protected cookie, sign-in attempts are rate-limited, and you can sign out of every device from Settings. If we ever have a breach that affects you, we’ll tell you and the Data Protection Board as the law requires.</p>
      </section>
      <section>
        <h2>Contact and Grievance Officer</h2>
        <p>Email <strong>{CONTACT}</strong>. See also our <Link href="/terms" className="font-medium text-ink underline underline-offset-2">Terms</Link>. If we change this policy in a way that matters, we’ll tell you in the app before it applies.</p>
      </section>
    </LegalPage>
  );
}
