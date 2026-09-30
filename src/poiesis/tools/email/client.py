"""
Email Client abstraction supporting IMAP/SMTP connections and mock backends (TASK-035).
Ensures safe offline fallback, graceful error handling, and testability.
"""
from abc import ABC, abstractmethod
import asyncio
from datetime import date, datetime, timedelta, timezone
import email
from email.header import decode_header
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import imaplib
import smtplib
import socket
from typing import Any, Dict, List, Optional, Tuple

from poiesis.config import settings
from poiesis.observability.logging import get_logger
from poiesis.tools.email.common import (
    EmailMessage,
    EmailNotFoundError,
    EmailOfflineError,
    EmailSummary,
    parse_rfc822_date,
)

logger = get_logger("tools.email.client")


def _decode_mime_words(raw_header: Optional[str]) -> str:
    """Safely decode RFC 2047 encoded MIME header strings."""
    if not raw_header:
        return ""
    decoded_fragments = []
    for fragment, charset in decode_header(raw_header):
        if isinstance(fragment, bytes):
            enc = charset or "utf-8"
            try:
                decoded_fragments.append(fragment.decode(enc, errors="replace"))
            except Exception:
                decoded_fragments.append(fragment.decode("utf-8", errors="replace"))
        else:
            decoded_fragments.append(str(fragment))
    return "".join(decoded_fragments).strip()


def _extract_body_text(msg: email.message.Message) -> str:
    """Extract plain text body or fallback to html decoded text from an email.Message."""
    if msg.is_multipart():
        for part in msg.walk():
            content_type = part.get_content_type()
            content_disposition = str(part.get("Content-Disposition", ""))
            if content_type == "text/plain" and "attachment" not in content_disposition:
                payload = part.get_payload(decode=True)
                charset = part.get_content_charset() or "utf-8"
                return payload.decode(charset, errors="replace")
        # Fallback to text/html
        for part in msg.walk():
            if part.get_content_type() == "text/html":
                payload = part.get_payload(decode=True)
                charset = part.get_content_charset() or "utf-8"
                return payload.decode(charset, errors="replace")
    else:
        payload = msg.get_payload(decode=True)
        charset = msg.get_content_charset() or "utf-8"
        if payload:
            return payload.decode(charset, errors="replace")
    return ""


class BaseEmailBackend(ABC):
    """Abstract interface for email fetch and delivery backends."""

    @abstractmethod
    async def list_emails(
        self,
        query: Optional[str] = None,
        from_: Optional[str] = None,
        since_date: Optional[datetime] = None,
        limit: int = 10,
    ) -> List[EmailSummary]:
        pass

    @abstractmethod
    async def get_email(self, email_id: str) -> Optional[EmailMessage]:
        pass

    @abstractmethod
    async def search_emails(self, query: str, limit: int = 10) -> List[EmailSummary]:
        pass

    @abstractmethod
    async def send_email(
        self,
        to: List[str],
        subject: str,
        body: str,
        cc: Optional[List[str]] = None,
        in_reply_to: Optional[str] = None,
    ) -> None:
        pass


class IMAPSMTPEmailBackend(BaseEmailBackend):
    """Live IMAP/SMTP implementation using Python standard library with async thread execution."""

    def __init__(
        self,
        imap_host: Optional[str] = None,
        imap_port: Optional[int] = None,
        imap_ssl: Optional[bool] = None,
        smtp_host: Optional[str] = None,
        smtp_port: Optional[int] = None,
        smtp_starttls: Optional[bool] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        default_from: Optional[str] = None,
    ) -> None:
        self.imap_host = imap_host or settings.EMAIL_IMAP_HOST
        self.imap_port = imap_port or settings.EMAIL_IMAP_PORT
        self.imap_ssl = imap_ssl if imap_ssl is not None else settings.EMAIL_IMAP_SSL
        self.smtp_host = smtp_host or settings.EMAIL_SMTP_HOST
        self.smtp_port = smtp_port or settings.EMAIL_SMTP_PORT
        self.smtp_starttls = smtp_starttls if smtp_starttls is not None else settings.EMAIL_SMTP_STARTTLS
        self.username = username or settings.EMAIL_USERNAME
        pwd_val = settings.EMAIL_PASSWORD.get_secret_value() if settings.EMAIL_PASSWORD else None
        self.password = password or pwd_val
        self.default_from = default_from or settings.EMAIL_FROM or self.username

    def _connect_imap_sync(self) -> imaplib.IMAP4:
        if not self.imap_host or not self.username or not self.password:
            raise EmailOfflineError(
                "Email service is unconfigured or credentials are missing. Please check EMAIL_IMAP_HOST, EMAIL_USERNAME, and EMAIL_PASSWORD."
            )
        try:
            if self.imap_ssl:
                client = imaplib.IMAP4_SSL(self.imap_host, self.imap_port, timeout=10)
            else:
                client = imaplib.IMAP4(self.imap_host, self.imap_port, timeout=10)
            client.login(self.username, self.password)
            return client
        except (socket.error, OSError, imaplib.IMAP4.error) as err:
            logger.warning("IMAP connection failed", error=str(err), host=self.imap_host)
            raise EmailOfflineError(
                f"Email service is currently offline or unreachable: {err}"
            ) from err

    def _connect_smtp_sync(self) -> smtplib.SMTP:
        if not self.smtp_host or not self.username or not self.password:
            raise EmailOfflineError(
                "SMTP service is unconfigured or credentials are missing. Please check EMAIL_SMTP_HOST, EMAIL_USERNAME, and EMAIL_PASSWORD."
            )
        try:
            if self.smtp_port == 465:
                server: smtplib.SMTP = smtplib.SMTP_SSL(self.smtp_host, self.smtp_port, timeout=10)
            else:
                server = smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=10)
                if self.smtp_starttls:
                    server.starttls()
            server.login(self.username, self.password)
            return server
        except (socket.error, OSError, smtplib.SMTPException) as err:
            logger.warning("SMTP connection failed", error=str(err), host=self.smtp_host)
            raise EmailOfflineError(
                f"Email sending service is currently offline or unreachable: {err}"
            ) from err

    async def list_emails(
        self,
        query: Optional[str] = None,
        from_: Optional[str] = None,
        since_date: Optional[datetime] = None,
        limit: int = 10,
    ) -> List[EmailSummary]:
        return await asyncio.to_thread(self._list_emails_sync, query, from_, since_date, limit)

    def _list_emails_sync(
        self,
        query: Optional[str] = None,
        from_: Optional[str] = None,
        since_date: Optional[datetime] = None,
        limit: int = 10,
    ) -> List[EmailSummary]:
        client = self._connect_imap_sync()
        try:
            client.select("INBOX", readonly=True)
            criteria = []
            if from_:
                criteria.append(f'(FROM "{from_}")')
            if since_date:
                imap_date = since_date.strftime("%d-%b-%Y")
                criteria.append(f'(SINCE "{imap_date}")')
            if query:
                criteria.append(f'(TEXT "{query}")')

            search_query = " ".join(criteria) if criteria else "ALL"
            typ, data = client.search(None, search_query)
            if typ != "OK" or not data or not data[0]:
                return []

            email_ids = data[0].split()
            # Newest emails first
            email_ids.reverse()
            selected_ids = email_ids[:limit]

            summaries: List[EmailSummary] = []
            for eid in selected_ids:
                eid_str = eid.decode("utf-8")
                res, fetch_data = client.fetch(eid, "(BODY.PEEK[HEADER.FIELDS (SUBJECT FROM TO DATE)])")
                if res != "OK" or not fetch_data or not fetch_data[0]:
                    continue
                header_raw = fetch_data[0][1]
                msg = email.message_from_bytes(header_raw)
                sender = _decode_mime_words(msg.get("From", "Unknown"))
                subject = _decode_mime_words(msg.get("Subject", "(No Subject)"))
                date_val = parse_rfc822_date(msg.get("Date"))

                to_recips = [_decode_mime_words(t.strip()) for t in msg.get("To", "").split(",") if t.strip()]

                summaries.append(
                    EmailSummary(
                        id=eid_str,
                        sender=sender,
                        to=to_recips,
                        subject=subject,
                        snippet=subject,
                        date=date_val,
                    )
                )
            return summaries
        finally:
            try:
                client.close()
                client.logout()
            except Exception:
                pass

    async def get_email(self, email_id: str) -> Optional[EmailMessage]:
        return await asyncio.to_thread(self._get_email_sync, email_id)

    def _get_email_sync(self, email_id: str) -> Optional[EmailMessage]:
        client = self._connect_imap_sync()
        try:
            client.select("INBOX", readonly=True)
            typ, data = client.fetch(email_id.encode("utf-8"), "(RFC822)")
            if typ != "OK" or not data or not data[0] or not isinstance(data[0], tuple):
                return None

            raw_bytes = data[0][1]
            msg = email.message_from_bytes(raw_bytes)
            sender = _decode_mime_words(msg.get("From", "Unknown"))
            subject = _decode_mime_words(msg.get("Subject", "(No Subject)"))
            date_val = parse_rfc822_date(msg.get("Date"))
            to_recips = [_decode_mime_words(t.strip()) for t in msg.get("To", "").split(",") if t.strip()]
            cc_recips = [_decode_mime_words(c.strip()) for c in msg.get("Cc", "").split(",") if c.strip()] or None
            body_text = _extract_body_text(msg)

            return EmailMessage(
                id=email_id,
                sender=sender,
                to=to_recips,
                cc=cc_recips,
                subject=subject,
                body=body_text.strip(),
                date=date_val,
            )
        finally:
            try:
                client.close()
                client.logout()
            except Exception:
                pass

    async def search_emails(self, query: str, limit: int = 10) -> List[EmailSummary]:
        return await self.list_emails(query=query, limit=limit)

    async def send_email(
        self,
        to: List[str],
        subject: str,
        body: str,
        cc: Optional[List[str]] = None,
        in_reply_to: Optional[str] = None,
    ) -> None:
        await asyncio.to_thread(self._send_email_sync, to, subject, body, cc, in_reply_to)

    def _send_email_sync(
        self,
        to: List[str],
        subject: str,
        body: str,
        cc: Optional[List[str]] = None,
        in_reply_to: Optional[str] = None,
    ) -> None:
        server = self._connect_smtp_sync()
        try:
            msg = MIMEText(body, "plain", "utf-8")
            msg["Subject"] = subject
            msg["From"] = self.default_from
            msg["To"] = ", ".join(to)
            if cc:
                msg["Cc"] = ", ".join(cc)
            if in_reply_to:
                msg["In-Reply-To"] = in_reply_to
                msg["References"] = in_reply_to

            recipients = list(to)
            if cc:
                recipients.extend(cc)

            server.sendmail(self.default_from, recipients, msg.as_string())
            logger.info("Email sent successfully", recipients=recipients, subject=subject)
        finally:
            try:
                server.quit()
            except Exception:
                pass


class MockEmailBackend(BaseEmailBackend):
    """In-memory backend for deterministic testing and simulated offline behavior."""

    def __init__(self, is_offline: bool = False) -> None:
        self.is_offline = is_offline
        self.emails: Dict[str, EmailMessage] = {}
        self.sent_messages: List[Dict[str, Any]] = []

    def add_email(self, msg: EmailMessage) -> None:
        """Helper to seed simulated emails."""
        self.emails[msg.id] = msg

    async def list_emails(
        self,
        query: Optional[str] = None,
        from_: Optional[str] = None,
        since_date: Optional[datetime] = None,
        limit: int = 10,
    ) -> List[EmailSummary]:
        if self.is_offline:
            raise EmailOfflineError("Email service is currently offline or unreachable.")

        results: List[EmailSummary] = []
        for msg in sorted(self.emails.values(), key=lambda m: m.date, reverse=True):
            if from_ and from_.lower() not in msg.sender.lower():
                continue
            if since_date and msg.date < since_date:
                continue
            if query:
                q_lower = query.lower()
                matches = (
                    q_lower in msg.subject.lower()
                    or q_lower in msg.body.lower()
                    or q_lower in msg.sender.lower()
                )
                if not matches:
                    continue

            snippet = msg.body[:120].replace("\n", " ").strip()
            results.append(
                EmailSummary(
                    id=msg.id,
                    sender=msg.sender,
                    to=msg.to,
                    subject=msg.subject,
                    snippet=snippet or msg.subject,
                    date=msg.date,
                )
            )
            if len(results) >= limit:
                break
        return results

    async def get_email(self, email_id: str) -> Optional[EmailMessage]:
        if self.is_offline:
            raise EmailOfflineError("Email service is currently offline or unreachable.")
        return self.emails.get(email_id)

    async def search_emails(self, query: str, limit: int = 10) -> List[EmailSummary]:
        return await self.list_emails(query=query, limit=limit)

    async def send_email(
        self,
        to: List[str],
        subject: str,
        body: str,
        cc: Optional[List[str]] = None,
        in_reply_to: Optional[str] = None,
    ) -> None:
        if self.is_offline:
            raise EmailOfflineError("Email sending service is currently offline or unreachable.")
        self.sent_messages.append({
            "to": to,
            "subject": subject,
            "body": body,
            "cc": cc,
            "in_reply_to": in_reply_to,
            "sent_at": datetime.now(timezone.utc),
        })


def _create_seeded_mock_backend() -> MockEmailBackend:
    """Instantiate a MockEmailBackend with realistic seed emails for development and testing."""
    backend = MockEmailBackend()
    now = datetime.now(timezone.utc)
    backend.add_email(
        EmailMessage(
            id="msg_rahul_1",
            sender="Rahul Sharma <rahul@example.com>",
            to=["user@example.com"],
            subject="Poiesis Project Update & Next Steps",
            body="Hey, following up on the project. Let me know what time works best for you tomorrow or Friday to review the architecture.",
            date=now - timedelta(hours=2),
        )
    )
    backend.add_email(
        EmailMessage(
            id="msg_manager_1",
            sender="Engineering Manager <manager@example.com>",
            to=["user@example.com"],
            subject="Sprint sync and priority roadmap",
            body="Hi team, please ensure all task updates for this week are logged before our Friday planning session.",
            date=now - timedelta(hours=4),
        )
    )
    backend.add_email(
        EmailMessage(
            id="msg_sarah_1",
            sender="Sarah Jenkins <sarah@example.com>",
            to=["user@example.com"],
            subject="Design review deck",
            body="Here is the finalized design deck for review.",
            date=now - timedelta(days=1),
        )
    )
    return backend


class EmailClient:
    """Singleton/wrapper holding the active email backend."""

    def __init__(self, backend: Optional[BaseEmailBackend] = None) -> None:
        if backend is not None:
            self.backend = backend
        elif settings.EMAIL_IMAP_HOST and settings.EMAIL_USERNAME:
            self.backend = IMAPSMTPEmailBackend()
        else:
            logger.info("Email service using MockEmailBackend (no live EMAIL_IMAP_HOST credentials configured)")
            self.backend = _create_seeded_mock_backend()

    def set_backend(self, backend: BaseEmailBackend) -> None:
        self.backend = backend

    async def list_emails(
        self,
        query: Optional[str] = None,
        from_: Optional[str] = None,
        since_date: Optional[datetime] = None,
        limit: int = 10,
    ) -> List[EmailSummary]:
        return await self.backend.list_emails(query=query, from_=from_, since_date=since_date, limit=limit)

    async def get_email(self, email_id: str) -> Optional[EmailMessage]:
        return await self.backend.get_email(email_id)

    async def search_emails(self, query: str, limit: int = 10) -> List[EmailSummary]:
        return await self.backend.search_emails(query=query, limit=limit)

    async def send_email(
        self,
        to: List[str],
        subject: str,
        body: str,
        cc: Optional[List[str]] = None,
        in_reply_to: Optional[str] = None,
    ) -> None:
        await self.backend.send_email(to=to, subject=subject, body=body, cc=cc, in_reply_to=in_reply_to)


_default_client: Optional[EmailClient] = None


def get_email_client(backend: Optional[BaseEmailBackend] = None) -> EmailClient:
    """Resolve global EmailClient singleton or instantiate with injected backend."""
    global _default_client
    if backend is not None:
        return EmailClient(backend=backend)
    if _default_client is None:
        _default_client = EmailClient()
    return _default_client
