# Ting Power

Ting Power reads your Ting (Whisker Labs) sensors from the Ting cloud, the same data the Ting phone app shows. Enter the email and password you use in the Ting app in the plugin settings. Ting sends its own power outage notices within about a minute, and this plugin follows them. Each Ting gets a node: Power (Power On or Power Out), Voltage (last known), Voltage Data Age (Ting uploads voltage history hours late), Fire Hazard, Frozen Pipe, Lowest Today and Highest Today. The Home Power node says Power Out only when EVERY Ting is out, One Phase Out when only some are out, and Power On otherwise. Outage Scope tells whether the outage is My House Only or the Neighborhood (Ting's community outage notice), Outage Age is how long the outage has lasted, and Brownout shows a recent brownout notice. The setting names gives each Ting a label in order of serial number. This uses Ting's unofficial interface, which can change without notice. The controller has Refresh Now and Restart Plugin commands.

## Phone alerts

Phone alerts are off until you turn them on. To get a UD Mobile alert when home power goes out, or a Ting sensor reports a fire hazard, frozen pipe risk or brownout, add the setting **phone_alerts** = yes on the Configuration page. You also get one when it is OK again. You need the UD Mobile app with notifications on; there is no key to enter. To alert one UD Mobile group only, add **alert_group** with the group name as UD Mobile shows it. To leave some alerts out, add alert_skip with their names, separated by commas (power, fire hazard, frozen pipe, brownout, sensor not reporting). This is a convenience, not a safety device. To try it, reload the eisy page and press **Send Test Alert** on the Ting Power controller node. Values are checked once a minute, starting a few minutes after the plugin starts. You can also add alert_message to use your own wording ({what} marks what happened), and alert_groups (Name=group) to send certain nodes to their own group.

### Phone alerts, step by step

1. On your phone, install the UD Mobile app, sign in to this eisy and allow notifications.
2. Open the Ting Power Configuration page, add the setting **phone_alerts** with the value **yes**, and press Save.
3. Optional: to alert one UD Mobile group only, add **alert_group** with the group name exactly as UD Mobile shows it.
4. Reload the eisy page, open the Ting Power controller node and press **Send Test Alert**. Your phone gets a test alert.

Plugin page: https://github.com/macjeff/ting-power-eisy
Alexa Devices plugin (needed for spoken alerts): https://github.com/macjeff/alexa-devices-eisy

## Alexa spoken alerts

Ting Power can also say its alerts out loud on your Amazon Echo. This needs the **Alexa Devices** plugin by macjeff, version 2.2 or newer, from the eisy plugin store. Instructions and details: https://github.com/macjeff/alexa-devices-eisy

Spoken alerts are off until you turn them on. No Amazon skill, extra key or program is needed.

### Step 1: set up Alexa Devices (once for all your plugins)

Skip this if Alexa Devices already works on your eisy.

1. In the eisy plugin store, install **Alexa Devices**.
2. In your Amazon account, turn on 2-step verification with an authenticator app. Text message codes do not work.
3. Open the Alexa Devices Configuration page and enter your Amazon **email** and **password**.
4. Wait for a new code in the authenticator app, type the 6 digits in **code** within about 30 seconds, press Save, and restart Alexa Devices once.
5. Wait about 2 minutes until your Echo devices show as nodes. Do not restart again while it says Signing in.

### Step 2: turn on spoken alerts in Ting Power

1. Open the Ting Power Configuration page.
2. Add the setting **alexa_alerts** with the value **yes**.
3. Press Save. No restart is needed.
4. Reload the eisy page, open the Ting Power controller node and press **Send Test Alert**. Your Echo says: Ting Power. Test alert. Spoken alerts are working.

Alexa says when home power goes out, and when a Ting sensor reports a fire hazard, frozen pipe risk or brownout. It also says when each is OK again. It is checked once a minute, starting a few minutes after the plugin starts.

### Optional settings

- **alexa_device**: which Echo or speaker group speaks. Leave it empty and every Echo speaks. To use one, type its **name** (for example `Kitchen`) or its **number** (for example `5`). Capitals, spaces and apostrophes do not matter: `Jeffs office` finds Jeff's office. Names need Alexa Devices 2.2 or newer. See "Pick which Echo speaks" below for how to find the name and the number.
- **alexa_message**: your own wording, with {what} where the alert goes, for example: Heads up. {what}
- Start alexa_message with [announce] to get the announcement chime, or with [device Kitchen] or [device 3] to use one Echo by name or number.
- **alert_skip** leaves alerts out, with their names separated by commas: power, fire hazard, frozen pipe, brownout.
- They can be spoken at any hour, including at night.
- An Echo without power cannot speak: battery backup for the Echo, router, internet and eisy is needed to hear an outage.
- This is a convenience, not a safety device. Keep the Ting app alerts on.

### Pick which Echo speaks

By default every Echo speaks. To use just one:

1. In eisy-ui, open the **Alexa Devices** plugin and click its **Announcements** node.
2. Press **Set Target**. The list shows every Echo and speaker group with its number, like **Kitchen (5)** or **Jeffs office (11)**. Do not choose one; just read it and close the list.
3. Open this plugin's **Configuration** page, add the setting **alexa_device**, and type the name (`Kitchen`) or the number (`5`). Press **Save**.
4. Press **Send Test Alert** on this plugin's controller node and listen. The Echo you picked should speak.

Good to know:
- A name or a number both work. Names are easier to read; numbers are shorter.
- If two Echos have similar names, type the whole name. A name that fits two Echos is refused, and the log says so.
- If the name matches no Echo, nothing is spoken and the log says "no Echo called ...". Check the spelling against the Set Target list.
- Speaker groups work too, so one group can reach many Echos.
- If you ever delete and reinstall Alexa Devices, names keep working, but numbers might change. Check the Set Target list again.
- To pick the Echo for one message only, start `alexa_message` with `[device Kitchen]` or `[device 5]`. Start it with `[announce]` for the announcement chime. You can use both: `[device Kitchen] [announce] Heads up. {what}`.

### If you hear nothing

- Check that alexa_alerts is yes and that you pressed Save.
- Check that Alexa Devices is running, signed in and version 2.2 or newer.
- Check the alexa_device name or number against the Set Target list (see Pick which Echo speaks), or leave it empty.
- A request that Alexa Devices does not pick up within 2 minutes is dropped, so nothing is said late. The log of this plugin notes it the next time it speaks.



## Outage history and extra alerts

Home Power also shows **Last Outage** (minutes), **Outages This Month**, **Days Since Last Outage** (9999 means none yet) and **Longest Outage 30 Days** (minutes). They are kept on your eisy, so a restart does not lose them. An outage counts when Home Power says Power Out (every Ting out).

When power is back, the alert says how long it was out, for example: Power is back on at home after 47 minutes. This uses phone_alerts or alexa_alerts = yes like the other alerts.

These extra alerts are off until you add the setting. Each one can be left out by name with **alert_skip**, a comma list such as `long outage, flicker`:

- **long_outage_hours**: add a number such as 2. If power is still out after that many hours you get one reminder. alert_skip name: `long outage`.
- **flicker_count**: add a number such as 3. If that many short outages happen within 24 hours you get one message, Power is flickering. A short outage is one that lasts **flicker_minutes** or less (default 5). alert_skip name: `flicker`.
- **sensor_hours** (default 3): if Ting cannot be read for that many hours (no internet, or the Ting cloud is down) you get one message, and one more when it is readable again. alert_skip name: `sensor trouble`.

**outage_phone**: type the outage phone number of your electric company and an Outage Line node shows it in its name. The number is not looked up for you.

The daily report (report_time) also says how many outages there were in the last 30 days, the longest one, and when the last one was. Send Test Alert tries the alerts and the report.

## Sensor not reporting and daily report

**Sensor not reporting:** each Ting node shows **Data Status**: Fresh, or Stale when its voltage data is 12 hours or more old (Ting uploads voltage hours late, so less is normal). With phone_alerts or alexa_alerts on, you get an alert when it turns Stale and one when it is Fresh again. To send only this alert to another UD Mobile group, add the setting `group for sensor not reporting` with the group name.

**Daily report:** for one message a day with home power and each Ting's lowest and highest voltage today, add `report_time` with a time such as `7:00 AM` or `19:00`, and Save. It goes to UD Mobile if phone_alerts is yes and is spoken if alexa_alerts is yes. Optional: `report_group` sends it to another UD Mobile group than alert_group. Without `report_time` there is no report. Press **Send Test Alert** to send it now.

## Changelog

1.1.0 - January 1, 2027
- Outage history on Home Power (last outage, outages this month, days since last outage, longest outage in 30 days).
- The power back alert says how long the outage lasted.
- New optional alerts: long outage, flicker, Ting cannot be read (long_outage_hours, flicker_count, flicker_minutes, sensor_hours).
- Optional Outage Line node (outage_phone).
- The daily report includes the last 30 days of outages.

1.0.1 - December 30, 2026
- The Echo for Alexa alerts can be chosen by its name (for example Kitchen) or its number. The Alexa instructions are rewritten step by step. Names need Alexa Devices 2.2 or newer.

1.0.0 - First release.

## Plugin notices

The messages this plugin shows on its own page about a problem (a failed sign-in, a lost connection and the like) can also alert you. Each is a separate setting, off until you add it: add a custom parameter named `Alert on plugin problem to UD Mobile` with the value `yes`, and/or one named `Alert on plugin problem to Alexa` with the value `yes`, then Save. Optional: `notice_group` sends the UD Mobile ones to another group than `alert_group`. Each problem is sent once, when it first appears. Alexa speaks on the Echo or speaker group set in `alexa_device` (empty is every Echo) and needs the Alexa Devices plugin.
