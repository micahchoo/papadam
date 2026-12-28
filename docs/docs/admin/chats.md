# Voice notes from WhatsApp and Telegram

Many people send voice notes each day and will never open a new app.
Connect a chat, and their voice waits in the collection until a keeper opens it to everybody.

A stranger can send nothing. The first message must carry the guest link of a collection,
and that link ends after seven days or when its places are used.

## Telegram: free, ten minutes

1. In Telegram, write `/newbot` to **@BotFather**. Give the bot a name.
2. Put the token and the name of the bot into `deploy/service_config.env`:

    ```
    TELEGRAM_BOT_TOKEN=…
    TELEGRAM_BOT_NAME=our_archive_bot
    ```

3. Start again: `docker compose up -d` in `deploy/`.
4. Make a guest link in a collection. You see a second link for Telegram. Open it and send a voice note.

The server asks Telegram for new messages every ten seconds. So this also works in a
village without a public address, as long as the server can reach the internet.
A voice note can have 20 MB.

## WhatsApp: a business number, and a public address

You need a Meta business account, a phone number that no WhatsApp app uses, and an
`https://` address for this archive. Meta can ask money for messages; look at its prices first.

1. At `developers.facebook.com`, make an app of the kind **Business** and add **WhatsApp**.
2. Put five values into `deploy/service_config.env`:

    | Name | Where it is |
    |---|---|
    | `WHATSAPP_NUMBER` | The phone number with the country code, digits only |
    | `WHATSAPP_NUMBER_ID` | WhatsApp → API setup → Phone number ID |
    | `WHATSAPP_TOKEN` | A permanent token of a system user |
    | `WHATSAPP_APP_SECRET` | App settings → Basic → App secret |
    | `WHATSAPP_VERIFY_WORD` | A long word that you make up |

3. Start again: `docker compose up -d` in `deploy/`.
4. In the app at Meta, open **WhatsApp → Configuration**. The callback address is
   `https://<your archive>/api/v1/whatsapp/`, and the verify token is your word.
   Subscribe to **messages**.

## What the archive keeps

The recording, and the name that the person has in the chat. It does not keep the phone number:
it keeps a fingerprint of it for 30 days, so that the person can take the last voice back.
The company of the chat also sees the message. Tell people that before they send something private.

## It does not work

- **No link for the chat**: a value is missing in the settings. Telegram needs both, and
  WhatsApp needs at least the number and the token.
- **The bot does not answer**: look at `docker compose logs bg-app`. `telegram_silent` means that the
  server cannot reach Telegram, or that the token is wrong.
- **Meta says that the callback is not valid**: the verify word is not the same, or the address has no `https`.
- **The bot says to open the link first**: the link is old. Make a new one.
