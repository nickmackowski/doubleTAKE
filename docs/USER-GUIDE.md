# DoubleTake user guide

Everything the app does, screen by screen, and the commands behind it. For a short
overview see the [README](../README.md); for how backups are verified, see
[How it works](HOW-IT-WORKS.md).

Run the commands in a terminal on the tablet itself, logged in at its own screen. The
system gives camera access to whoever is logged in at the screen, so the same commands
over SSH can report that no camera was found.

## Install

First, the system: Rocky Linux 9 (recommended), Red Hat Enterprise Linux 9 or AlmaLinux 9,
or Fedora (best effort: it runs, but your mileage may vary). When installing it, choose **Workstation** or **Server with GUI**
as the base environment. A Minimal install has no desktop, and DoubleTake needs one: the
login screen for Start at power-on, the kiosk session for DoubleTake only, Wi-Fi, sound,
and the desktop itself for maintenance mode.

Then DoubleTake, two ways: the package, which is the easy one, or setup.sh from the source.

Or both at once: the **installer stick** puts Rocky Linux 9 and DoubleTake on the tablet
together, as an appliance, and erases whatever was on it.

### The installer stick

1. Download `doubletake-<version>-installer.iso` and `SHA256SUMS-iso` from the latest
   release. Check it if you like: `sha256sum -c SHA256SUMS-iso` in the same folder.
2. Write it to a USB stick (2 GB or more; everything on the stick goes) with Fedora Media
   Writer or balenaEtcher.
3. Start the tablet from the stick: on the Dells, F12 at the Dell logo; on other tablets,
   the firmware's boot menu.
4. The text step, one screen at a time:
   - **A network.** A cable (a dock or a USB-C adapter) is used first. Otherwise it lists
     the Wi-Fi networks in sight: pick one by its number and type the password (h for a
     hidden network, r to look again). Rocky Linux's packages come from the internet
     during the install, about 2 GB.
   - **The user name and password** for the tablet itself (Maintenance mode, updates). The
     tablet's serial number is offered as the name: the Dell service tag, or the last six
     characters of a longer serial. Enter takes it.
   - **The time zone**, asked when the network cannot tell, with each zone's time beside it.
   - **Ready to install:** the tablet, the user, the time zone, its name on the network
     (`dt-<serial>`) and the drive it will use. **Type ERASE** to install. ZONE changes the
     time zone, OFF turns the tablet off. Nothing is erased before ERASE.
5. The install runs by itself, 15 to 30 minutes, with each step listed on the screen and a
   thin line filling from orange to green. The tablet restarts into DoubleTake's welcome
   pages, which ask the rest (the DoubleTake password, Copy 2, the NAS, and so on).

The drive is laid out for photos: 25 GB for the system, the rest for `/home`, where the
photos live. The tablet comes up as an appliance: the 12-hour clock, only the apps
DoubleTake needs, power on Balanced, the NAS named DoubleTake_NAS and the hotspot
DoubleTake_HS. Updates come in Maintenance mode, as with the package.

### The package

Download `doubletake-<version>.zip` from the latest release and unpack it (double-click
it in Files). It holds the package for Red Hat, Rocky and Alma 9 (`el9`), the one for
Fedora (`fc`), and `install.sh`, which picks the right one. The packages and install.sh are
also on the release on their own. Then, in the unpacked folder, as the tablet's own user
(an administrator: in the wheel group):

    bash install.sh

It checks the system, asks for the tablet's password once, and on Red Hat offers to
register the system if it is not yet (without that, the install stops with "nothing
provides samba"). Then it installs the package: the system fetches Samba, Firefox and the
rest from its own software sources, and the camera library comes inside the package. The
program goes in `/usr/share/doubletake`, the `doubletake` command in `/usr/bin`, and the
helper in `/usr/libexec`.

Then, still in the terminal, `doubletake setup` asks the questions, one at a time:

1. **The system part**, once: the built-in NAS (off until you switch it on), the
   DoubleTake boot screen (on), the boot menu entry, and the rule that lets the screens
   switch them. A clock counts while the boot screen is built, a few minutes.
2. The DoubleTake password, what to copy, Copy 2 (a new card or drive is erased only after
   you type AGREE), the built-in NAS login and switch, where the share opens, the hotspot,
   and how the tablet starts.
3. A restart, and DoubleTake comes up.

Enter keeps what is shown, and Ctrl-C stops with everything answered so far kept. Run
`doubletake setup` again any time. On the screens, **Settings, Device, Reconfigure** walks
through the same choices; the system part is done only in the terminal, and anything that
needs it says "Not set up yet. In a terminal: doubletake setup".

**Upgrading:** run `bash install.sh` next to the new package. Photos, records and settings
are kept. Double-clicking the package opens the system's own installer instead, which
installs the package but skips install.sh's checks; use install.sh.

**Removing:** `sudo dnf remove doubletake` switches the NAS off, puts the boot screen, the
desktop and the boot menu back as they were, and removes the screens' rule. Photos,
records and settings are kept.

### From the source

Clone the repository or unpack a release anywhere, for example in Downloads, then:

    cd doubletake
    ./setup.sh

The script installs the camera tools, stops the desktop from grabbing the camera,
installs the program into `~/DoubleTake` and the `doubletake` command. It asks
before changing anything. Afterwards the unpacked folder is no longer needed.

Three places, each with one job:

| Folder | What is in it | Replaced by an upgrade? |
| --- | --- | --- |
| `~/DoubleTake` | The program | Yes |
| `~/Pictures/DoubleTake` | The photos, one folder per shoot | Never |
| `~/Documents/DoubleTake` | The records: what has been backed up, run logs, thumbnails | Never |

The settings stay in `~/.config/doubletake/config.json`.

**Upgrading:** press Exit on the screens, get the new version, and run `./setup.sh`
from it again. Setup replaces only `~/DoubleTake`. Photos and records are never
touched by an upgrade.

The tablet needs to be online, because the camera library is downloaded during setup.
A Red Hat system that is not registered works too: the script only asks dnf for
packages that are missing, and a normal desktop install already has them.

## The screens

    doubletake gui

This starts the engine and opens the screens full screen in Firefox. Leave the
terminal open: the engine runs there. For a normal Firefox window instead:

    doubletake gui --window

DoubleTake is also in the desktop's app list. Stop it with Settings, Device, Exit to
the desktop, or Ctrl-C in the terminal. Stopping is always safe. Anything part-way is picked up again next time.

What happens by itself:

- **The camera is found when it is plugged in.** The home screen reads its cards and
  shows how many photos are new. The first read after plugging in takes about a minute.
- **Start begins the backup.** Tap **Back up camera** on the home screen, or press P1 on
  the 7220, and copying starts straight away. If it cannot (the tablet's battery is too low
  off its charger, or there is not enough room), a message says why.
- **The second copy runs in the background.** It starts once a tenth of the backup from
  the camera is done and follows a little behind it, from the tablet's own drive: it only
  ever takes photos already verified on the tablet. As soon as the photos are on the
  tablet, the camera can be unplugged, and Copy 2 finishes by itself, with its progress on
  the home screen. It also starts by itself when the
  screens are opened and photos are still waiting. Pause and Resume are on its tile.
- **A new card or drive becomes DoubleTake's.** The second copy lives on a card or drive of its
  own. The first time a card or drive is seen, DoubleTake
  shows its name, size and what is on it, then asks three times: **Prepare for DoubleTake**,
  **Erase it** (listing everything that will go), and **Type AGREE**, plus the DoubleTake
  password if one is set. It then erases the whole drive, gives it one exFAT partition named
  `DT-COPY2` (readable on a Mac, Windows and Linux), and uses it silently from then on. **Not
  this one** leaves the drive untouched. A card already holding DoubleTake's copies from an
  earlier version is used as it is. The drive the system runs from, or the one holding the
  photos, is never offered.
- **The format check is always on screen.** Green only when every photo on the camera's
  cards is verified on the tablet and on the second copy.
- **Room for photos, in the bottom bar.** One number: how much more can still be backed
  up to both copies, which is the smaller room of the two (Copy 1 also holds the system,
  so it usually fills first). Each copy has its own icon: amber when Copy 2 has no card or
  drive, is switched off or paused, or the tablet's drive is under 20 GB; red when a copy is
  full or Copy 2 has stopped, with a word or two beside the label saying which. With no
  Copy 2 it reads "on the tablet only". A tap opens the tablet's status, with each copy's
  own numbers. **Detailed** (Settings › Display and theme › Bottom bar) shows the two copies
  side by side instead, each with its own free space or what is wrong with it; **Simple**
  is the one number. The grey cloud at the right end stands for the cloud copy coming in
  DoubleTake 2.0; the version is in Settings › Device › About and in the tablet's status.

Full screen runs a separate Firefox of its own, which Exit closes. It does
not touch your normal Firefox. If the screens are closed by accident, run
`doubletake gui` again: it finds the engine still running and opens the screens.

**Typing:** tapping a box that takes text, such as a Wi-Fi password, opens the app's own
keyboard at the bottom of the screen. A keyboard plugged into the tablet types into it
too, and Enter finishes. **Shift** (⇧) works as on a phone: one tap gives one capital, then
the keys go back to small letters; a quick second tap locks capitals on (the key lit) until
it is tapped again. Boxes for a name start each word with a capital by themselves. **@** and **.** sit either side of Space (simple names, such as a folder's, have **-** and **_** there, the only symbols they allow). A
password box has an eye (**Show** / **Hide**) at its right end.

The screens are served to this tablet only (127.0.0.1). Nothing is reachable from the
network. Reloading or closing the browser does not stop a backup: the engine keeps
going and the screens pick up wherever it is.

**Where a backup goes:** each backup copies only the photos that are new since the
last one, into a folder of its own: the day of the import, `import`, and a number:
`2026_1015_import_01`, then `2026_1015_import_02` the next time the camera is plugged in
that day. If the camera's cards
were not formatted in between, the records know what is already on the tablet, so the next
folder holds only the new photos. A backup stopped part-way is carried on in its own
folder.

**Backing up again soon after.** When an import was made in the last 12 hours, Start asks
where the photos go: one button for each of those imports (up to five, the most recent, in the order they were made: 01, 02, ...),
and **New folder**. One tap starts the backup. Football half-time: tap the first half's
import, and the game stays in one folder. A new game or a new family: New folder. After 12
hours without a backup, Start does not ask, and a new folder is made. P1 and unattended
backups never ask; they follow the rules below.

**Two cameras at one event.** Turn on **Shoot with more than one camera** in Settings ›
Backup rules. Then a camera that has no photos yet in the day's latest import joins it,
and a camera that is already in it starts a new one. Back up the D850 after game 1
(`_01`), then the D500 (it joins `_01`); after game 2 the D850 starts `_02` and the D500
joins it. The second camera goes in without asking. The copying screen says when it is adding to an
import, and with which camera.
P1 follows the same rule. Off (as it starts): every backup is an import of its own.

To try the screens without a camera, point them at any folder of photos:

    doubletake gui --source dir:/some/folder

For a short test, limit how many photos each backup from the screens copies:

    doubletake gui --limit 50

**Getting around:** ‹ at the top left goes back one screen. Deeper in (a shoot's photos,
the viewer, the editor, Exports) « sits next to it and goes straight to the home screen.
Edits are kept either way.

### Shoot library

Tap a shoot on the home screen's Shoot Library tile to go straight to its photos, or
tap the tile's title for the list of all shoots. Each shoot shows a picture of its
first photo and where its copies are:
on Copy 1 (the tablet) and on Copy 2. Tap the picture or View Photos to see its photos.

**Deleting shoots.** DoubleTake's job is the two copies; keeping the photos safe after that,
on your editing workstation, is yours. So once a shoot is there, delete it from the tablet:
tap **Choose** on each shoot to delete (one or several), then **Delete** at the bottom. It
asks once, with the size, and for the DoubleTake password if one is set, then removes the
shoots from Copy 1 and Copy 2. It cannot be undone.

- **A shoot is kept for a day after its last photo was copied**, in case something went
  wrong: until then it says when it can be deleted.
- A shoot being backed up right now cannot be deleted.
- Deleting removes only the photos DoubleTake copied and its report; anything else in a
  shoot's folder is left alone. If Copy 2 is out at the time, its copy is removed the next
  time it is connected.
- A deleted shoot stays in the list, greyed, and its photos are still recognised if they
  are still on the camera's card, so they are not copied again. The Camera cards tile then
  says they are on neither copy.
- Its number is not used again that day: after deleting `2026_1015_import_03`, the next
  import is `_04`.

Safe to Format counts Copy 1 and Copy 2 only.

### Photo viewer

- Tap a photo in the grid to open it. It is shown whole, in a mat: a frame of the same
  width on all four sides, on the screen's own colour. Swipe, the arrow buttons or the keyboard's arrow
  keys move between photos. The strip on the right shows the nearby frames.
- **Rotate** (↺, in the top bar next to Back, in the viewer and the editor) turns the photo
  90° counter-clockwise a tap (a portrait shot with the grip up stands up in one tap); four taps and it is back. For cameras that do not record which way up
  they were held, such as the Insta360; photos from most cameras (Nikon, Canon, Sony and
  phones) already come in the right way up. Only DoubleTake's pictures turn (the thumbnails, the viewer, the editor, exported
  JPEGs and so what goes to a phone); the photo file itself is never changed, so both
  copies keep matching their checksums, and the photo app on your computer shows it as the
  camera recorded it.
  A crop already made turns with the photo. Reset in the editor leaves the turn as it is.
  The photo on screen turns the moment you tap; the sharper picture follows a moment later.
- **Email** (✉, next to Rotate) sends this photo by email, with your edits, its turn and the
  watermark. It is made on the spot and nothing is added to Exports. See Email, below.
- **50%, 75% and 100%** zoom in to check focus. Double-tap a spot on the photo to look
  there at the level last chosen, drag to look around, and double-tap again (or Fit) to go
  back. The label shows the size of the picture being used: it is the JPEG preview the
  camera stores inside each RAW file (Nikon NEF, Sony ARW, Canon CR2 and CR3, Olympus
  ORF, Panasonic RW2, most DNGs), not the RAW data. Some cameras, mostly older ones, keep a
  smaller preview than the full photo; exports from them are as big as that preview. A DNG with no
  preview inside, such as the Insta360 Ace Pro 2's, is drawn from its sensor data instead,
  at half the sensor's size: the camera's white balance and an automatic brightness, good
  for choosing and checking photos but not a finished conversion. Making its pictures
  takes about a second each.
- **On the photo,** in its bottom-left corner: the file name, the day and time taken
  (`10-22-26  14:21:45`), then a dot
  and the exposure (shutter, aperture, ISO, focal length), read from the RAW file. It is
  one line, or two when the photo is too narrow for one (portrait photos), broken where the
  dot is. Zoomed in, it sits in the screen's bottom-left corner instead. **Tap the photo**
  to hide it, and again to show it; the choice stays for every photo until you tap again.
- **Sort:** at the top of a shoot's photos, by capture time or by name, either way round.
  Capture time, oldest first, is the default. The choice is remembered, and the viewer
  follows the same order.

### Photo names

Settings, Folders and naming, **Photo names**:

- **Rename photos on import:** off by default, so photos keep the camera's names. When on,
  each photo is given its new name as it comes off the camera.
- **Pattern:** tap a ready-made one, or Change to type your own. The parts:

  | Part | Becomes |
  | --- | --- |
  | `{date}` | the date it was taken: `2026-10-11` |
  | `{time}` | the time it was taken: `141205` |
  | `{shoot}` | the shoot name: `import` |
  | `{seq}` | a running number in the shoot: `0001` |
  | `{orig}` | the camera's own name: `DSC_4841` |
  | `{num}` | the camera's number: `4841` |
  | `{camera}` | the camera: `D850` |

  A pattern needs `{seq}`, `{orig}` or `{num}`, so every photo gets a different name. The
  running number follows capture order, and carries on when a later backup adds to the shoot.

**Rename** at the top of a shoot's photos renames a shoot that is already on the tablet. It
shows the first few old and new names before anything changes.

- The microSD card's copies are renamed at the same time, or, if the card is out, the next
  time it is put in. Both copies always end up matching.
- A RAW file and a JPEG shot together (`DSC_4841.NEF`, `DSC_4841.JPG`) get the same new name.
- The camera's own names are kept in the records, so photos still on the camera are still
  recognised and never copied twice, and Safe to Format is unaffected.
- A shoot marked as imported is not renamed, because your photo app would lose
  track of the files. Other files you put in a shoot folder keep their names.
- Nothing on the camera is ever renamed.

### Quick edits

Tap **Edit** in the viewer. The editor works on the JPEG the camera stores inside each RAW
file, so it is quick on the tablet and starts from what the camera's own JPEG looks
like. The RAW file is never changed, and real editing is still done from it, on your editing workstation.

- **Crop:** pick a shape (Free, Original, 3:2, 4:5, 1:1 or 16:9), then drag the box or its
  corners. An upright photo gets the upright version of the shape. **Done cropping** shows
  the result; **No crop** removes it.
- **Straighten:** up to 15 degrees either way. The picture is trimmed so no empty corners show.
- **Light:** exposure (in stops), contrast, highlights and shadows.
- **Colour:** temperature (warmer or cooler), tint, saturation, and black and white.
- **Detail:** sharpening.
- Double-tap a slider's name to put it back. **Hold for original** shows the photo as it
  came while held. **Reset** puts everything back.
- Edits are saved by themselves, as a small file per photo in
  `~/Documents/DoubleTake/edits/`. The grid marks edited photos, and exported ones.

### Exports

**Export JPEG** in the editor makes a new JPEG with the edits applied:

- **Size:** full size, 2048 px on the long side (suits social media) or 1080 px.
- **Quality:** High or Standard.
- **This photo**, or **All edited**: every edited photo in the shoot.

Exports go to `~/Pictures/DoubleTake/Exports/<shoot>/`, apart from the shoots. They keep
the camera model and the time the photo was taken. With your name set in Settings › Send
to phone, each one also carries it as the Artist, and `Copyright 2026 <name>, <website>`
as the Copyright. Exporting again replaces the earlier
JPEG. Deleting a shoot never removes its exports.
The **Exports** button in the shoot library (and in a shoot that has exports) shows them all.

Getting them off the tablet:

- **Choose which ones:** tap exports to tick them. The buttons then say **Send 3 to phone**
  and **Copy 3 to USB**. With none ticked they take all of them. **Select all** and
  **Clear** are at the top.
- **Send to phone:** the tablet's hotspot comes on if it is not already, and the screen shows
  two QR codes. Scan the first with the phone's camera to join the hotspot, then the second
  to open a page with the photos, the last exported first. Tap a photo to see it large,
  with Previous and Next (or a swipe) and All photos to go back. On an iPhone, press and
  hold the photo and choose Save to Photos (a download would go to Files, not Photos, so
  iPhones are shown only this); on Android, tap Save.
- **Keep sharing while you work:** tap **Done** and the box becomes a bar on the Exports
  screen (Show codes, Stop). Tick more photos, or export more from the editor, and the
  phone shows them within a few seconds, with no new codes to scan.
- The page is reachable only over the hotspot, its address holds a random code made fresh
  each time, it shows only the photos chosen, and it stops after 30 minutes or when you tap
  Stop. While the hotspot is on, the tablet is not on any other Wi-Fi network. If Send to
  phone turned the hotspot on, it turns it off again when sharing stops, and the tablet goes
  back to its Wi-Fi. A hotspot you turned on yourself stays on.
- **Your page:** Settings › Send to phone sets your name (the page reads "Photos from
  <name>"), your website, a logo, and up to four link buttons. **Preview the phone page**
  shows it as a phone will. The logo is kept on this tablet only: tap Choose and pick a PNG
  or JPEG; a PNG with a see-through background looks best on the dark page.
- **Email N:** emails the ticked exports (or all of them with none ticked). See Email, below.
- **Copy to USB:** plug in a stick, choose it, and tap Copy. The exports go to a folder
  called `DoubleTake Exports` on it, each one read back and compared. Nothing else on
  the stick is touched. **Eject** before pulling it out.
- **The NAS:** the Exports folder is part of the share, next to the shoots.
- Thumbnails are made the first time a shoot is opened and kept, so the second time is
  quick. They live in `~/Documents/DoubleTake/previews/` and are removed when a
  shoot is cleared.

### Email

DoubleTake can email photos from your own address, a Gmail or Google Workspace account.

- **Set it up once,** in Settings › Email: your address and a Google **app password** (made
  at myaccount.google.com › Security › 2-Step Verification › App passwords; 2-Step
  Verification has to be on). Your normal Google password does not work here. The app
  password shows as you type it (the eye hides it), and the letters are counted: Google's
  have 16, so a letter missed or typed twice shows before it is saved. **Send me a test**
  emails you. If the account refuses the sign-in, the message says so, with Google's own
  reason; "Is the tablet online?" means only that Google could not be reached. The app
  password is kept on the tablet only (readable by DoubleTake alone) and never shown on the
  screens again.
- **Message:** the words of the email. Left empty, it is the standard "Hi, here are 3
  photos from <your name>." Write your own with **Change** (the **↵ Line** key starts a new
  line); your website and links from Settings › Send to phone still follow it.
- **Contacts** has a page of its own (the **Contacts ›** line): A to Z with a letter over
  each group, **Search**, **+ Add a contact**, and **Edit** on each one (its name, its
  address, and **Delete**). **Recent addresses ›** lists the last ten typed in that are not
  in Contacts, each with **Save to contacts** and **Forget**, and **Clear all**.
- **Sending:** from the viewer (✉, one photo) or Exports (**Email N**). The box shows your
  six **most used** contacts (all of them when there are six or fewer) and the recent
  addresses: tap to pick. **+ Find or type** (or a tap on the To line) opens the keyboard:
  type part of a name and the matching contacts show above the keys, one tap adds them; or
  type a whole new address (the keyboard offers @gmail.com and the like) and Done. Choose
  2048 or 1080 px, and tap Send. After sending to a typed address it offers **Save to
  Contacts?**
- **What arrives:** "Photos from <your name>", laid out like the phone page: your logo, name,
  website and link buttons from Settings › Send to phone; your message (or the standard
  one); the photos in two columns, with the watermark if it is on (each can be opened full
  size and saved); the buttons again; and the DoubleTake mark. A big batch goes as several
  emails of up to about 17 MB each, "(1 of 2)" and so on.
- **Offline:** emails wait in the outbox and go by themselves once the tablet is on a
  network with the internet. A bar on the Exports screen shows what is waiting, with
  **Send now** and **Cancel**.

### Settings

- **Display and theme:** when the screen goes dark with no touch (2, 5 or 10 minutes, or
  never; never during a backup; the first touch or key only lights it again, and presses
  nothing) and, on battery, when the tablet sleeps (15 or 30 minutes,
  an hour, or never; never while photos are being copied); the boot screen (the DoubleTake icon in a turning orange and green ring while the tablet starts and shuts down,
  or the system's own; changing it takes a few minutes), and the look, Classic or Cockpit.
  With the boot screen on, the boot menu is hidden; tap F8 (Fn+F8) or Esc while the tablet
  starts to see it. Classic comes in Daylight, Slate,
  Night and Night Red; Cockpit in Cockpit Dark, Cockpit Light and Cockpit Red. The look changes only how the screens are
  drawn, never what they do. **Bottom bar:** Simple (one number for room) or Detailed (each
  copy on its own).
- **Folders and naming:** how shoot folders are named, and photo names.
- **Second copy:** on or off, where it goes (the microSD card, or a USB drive), and
  use or set aside the card or drive that is in. See below.
- **Network:** Wi-Fi and the hotspot. See below.
- **Email:** your account, Contacts and recent addresses. See Email, above.
- **Bluetooth:** keyboards, mice and the like. See below.
- **NAS:** the shared photos folder and SFTP. See below.
- **Backup rules:** what to copy (RAW only, RAW + JPEG, or everything with videos), what
  happens after a shoot is imported, and for how long it is kept. See What to copy, below.
- **Device:** start at power-on, Files and Terminal, exit to the desktop, the memory
  card, resets, and details about the tablet. See below.

### Network

The top bar shows the tablet's connections next to the batteries: **Wired** when a
network cable is connected, and the Wi-Fi network's name with its signal strength,
**Hotspot** while the tablet runs its own network, or **No Wi-Fi**.

Settings, Network:

- **Wi-Fi networks:** the networks in range, strongest first. Tap one to join it. A
  password is asked for, on the app's keyboard, only the first time; after that the
  tablet remembers it. The keyboard's **#+=** key gives the symbols passwords need, and
  **Show** shows what was typed.
- **Hotspot for the laptop:** switches on the tablet's own Wi-Fi network, so the laptop
  can join it directly with no router. The network name and password are shown there
  and can be changed. On the laptop the tablet is then at 10.42.0.1. While the hotspot
  is on, the tablet is not on any other Wi-Fi network, because one Wi-Fi card cannot do
  both; switching the hotspot off puts it back on a known network nearby.

- **FSDC (Field Station Direct Connect):** on by default. Plug a network cable from the tablet
  straight into the laptop, through USB network adapters on either end if needed. A cable
  first looks for a network as usual; when nothing answers for about 20 seconds, the
  tablet links to the laptop directly. The top bar shows **Linking…** with a laptop icon
  while it waits, then **FSDC**, lit up in green (red in the red looks, to keep your night vision), the way two computers
  do with no router: each gives itself an address starting 169.254. On the laptop, open
  `smb://<tablet>.local` (Finder: Go, Connect to Server). The share is open on the direct
  cable when **Network cable** is trusted in the NAS settings. Plugged into a router or the
  dock, the cable works as usual and nothing changes. The tablet never hands out addresses
  on a cable, so it cannot upset a network it is plugged into.

All of this goes through the desktop's NetworkManager, so networks joined here also show
in GNOME's own settings, and the other way round.

### Second copy on a USB drive

Settings, Second copy, **Where it goes**: microSD card or USB drive. Only the chosen kind is
used; a USB drive is ignored while microSD card is chosen, and the other way round.

- The first time a USB drive is plugged in, it is prepared as for a card: erased, after the
  same three checks, and kept for DoubleTake. A drive with several partitions, as drives
  formatted on a Mac or by Windows often are, counts as one drive.
- The drive need not stay plugged in. Backups go on without it; the home screen says
  **No USB drive**, and the camera cards are not called safe to format. When it is plugged
  back in, the photos waiting are copied to it by itself and each is read back.
- Use Eject in the Files app, or pause the second copy, before pulling the drive out while
  it is being written.
- Copy to USB in the photo viewer is for exports, and never offers the second-copy drive.

### The DoubleTake password

**Setting or changing it**

1. Settings, Device, **DoubleTake password**, then **Set** (or **Change** if one is set).
2. When changing it, type the current one first.
3. Type the new one, then type it again. It needs at least 10 characters; common
   passwords are refused. A few words with spaces, such as `ramp at dawn 27`, is easy to
   type on the screen keyboard and hard to guess. The eye (**Show**) at the right of the
   box shows what you typed.

To stop using one, tap **No password**, read the warning, and type the current password.

**If it is forgotten or lost**

The password cannot be cleared from the touch screens, so that someone who picks up the
tablet cannot simply remove it. Clearing it takes the tablet's own login (the Linux user
and password, not the DoubleTake one), from a text console. You need a keyboard: a USB
or Bluetooth one, or the tablet's keyboard cover if it has one.

1. With DoubleTake on the screen, press **Ctrl+Alt+F3**. A black text screen opens.
2. Log in with the tablet's own user name and password: the user set up when the OS was
   installed.
3. Type `sudo -i` and press Enter, and type the tablet's password again when asked.
4. Type the following and press Enter:

   ```
   /usr/local/libexec/doubletake-helper fs-password clear
   ```

   It answers `{"ok": true, "mode": "unset"}`.
5. Type `exit` twice to log out, then press **Ctrl+Alt+F1** (on some tablets **F2**) to
   return to DoubleTake.
6. Settings, Device: the password now shows as **Not set**. Set a new one.

If Ctrl+Alt+F3 does nothing, the keyboard's top row may be set to media keys: hold
**Fn** as well (Ctrl+Alt+Fn+F3), or press **Fn+Esc** once on a Dell keyboard to switch the
row to F keys. Or use either of the ways below.

### If the screens stop answering

Three ways to the desktop that do not need the screens. Each needs the tablet's own login
(the Linux user and password), not the DoubleTake password.

1. **The boot menu.** Restart the tablet (hold the power button if need be). When the Dell
   logo appears, tap **F8** about twice a second until a menu appears; on a keyboard whose top
   row starts as media keys, that is **Fn+F8**. Esc works on some
   keyboards; holding Shift often does not. The menu waits 3 seconds for the key. Choose
   **DoubleTake maintenance (desktop)**, listed with the system's own entries. The login screen
   asks for the tablet's password, then opens the plain desktop for one visit, as Maintenance
   mode does. Restart to return to DoubleTake. (UEFI Firmware Settings in the same menu, and
   F2 at the Dell logo, open the tablet's own firmware setup.)
2. **A text console.** Ctrl+Alt+F3, as above, to run a command such as an upgrade's setup.
3. **Another computer.** From a Mac or PC on the same network, open a terminal and type
   `ssh <your-user>@<tablet-name>.local`, with the tablet's password. This works when the
   tablet's remote login (sshd) is on, as it is on a standard Red Hat install.

The wait after wrong tries is cleared at the same time.

**If the tablet's own password is forgotten as well**, DoubleTake cannot help: reset the
Linux user's password with your OS's recovery procedure (for RHEL, booting to the rescue
target from the installation media), then follow the steps above.

### Unattended backup

Settings, Backup rules, **Back up when the camera is plugged in** (off at first).

- Plug in the camera. A countdown shows for 10 seconds with **Cancel** (to only look at the
  camera) and **Start now**. Then the new photos are copied as usual,
  verified, and the second copy follows.
- Each unattended backup is an import of its own: `2026_1013_import_01`, then
  `2026_1013_import_02` for the next one that day.
- **What to copy** and the battery rules apply: below 10% it does not start, and the screen
  says why.
- **Dark screen between backups** (on): a minute after the last touch on the result, the
  screen goes dark. The tablet stays awake: plugging in the camera, or a touch, lights it.
- Formatting the camera's cards is never done for you. The cards tile says whether it is safe.
- The backup beeps (below) say when it starts and when it is done.
- Switching it on sets **On battery, sleep after** (Settings, Display) to Never: the tablet
  waits awake with the screen dark, because plugging in the camera may not wake a sleeping
  tablet (that depends on its firmware). If you choose a sleep time anyway, press the power
  button before plugging in; the countdown starts as soon as the screens are back. While
  photos are being copied, the tablet never goes to sleep.

### Backup beeps

Settings, Backup rules, **Backup beeps** (on). Every backup, whether started on the
screen, with P1 or by itself when the camera is plugged in:

- **One beep:** the backup has started.
- **Two beeps:** it is done, every photo copied and checked. Also straight away when P1
  finds nothing new on the camera.
- **Three low beeps:** it needs a look: it could not start (no camera, a battery too low),
  or it stopped with a problem. The screen says what.
- A backup you stop yourself makes no sound.

### What to copy

Settings, Backup rules, **What to copy**:

- **RAW only:** RAW files (NEF, CR3, ARW, DNG and the rest) and anything that belongs to
  one, such as a voice memo. JPEGs and videos stay on the camera.
- **RAW + JPEG** (the default): RAW and JPEG photos. Videos stay on the camera.
- **Everything:** every file in the camera's DCIM folder, videos too.

What is left on the camera is counted on the camera cards tile. The camera cards are never called
safe to format while anything is left on them: the card tile says the copied photos are
safe, and how many JPEGs or videos would be lost by formatting. Changing the setting reads
the camera again.

One exception, for cameras that cannot shoot RAW alone (the Insta360 Ace Pro 2 offers only
RAW + JPEG, or JPEG): with **RAW only**, the JPEG the camera made beside each RAW is not
needed. It does not keep the cards from being safe to format once its RAW is on Copy 1 and
Copy 2. It is read once, straight from the camera, to make the RAW's thumbnail and screen
picture (the camera's own colours), and is not kept: it never lands in the shoot folder, on
Copy 2 or on the NAS. A JPEG with no RAW beside it still counts as left on the camera.

### Supported cameras

Every camera's files are backed up: copied to both copies and verified, whatever the brand,
so Safe to Format means the same for all of them. What differs is the pictures (thumbnails,
the viewer, edits, exports, Send to phone, email). For RAW files they come from the JPEG
preview each camera stores inside its files, and DoubleTake reads these:

| Brand | RAW files | Pictures from |
| --- | --- | --- |
| Nikon | NEF, NRW | the camera's preview, full size on recent bodies |
| Sony | ARW | the preview, full size on recent bodies |
| Canon | CR3, CR2 | the preview, full size on recent bodies, smaller on early ones |
| Fujifilm | RAF | the preview (often smaller than the photo) |
| Olympus / OM System | ORF | the preview (3200 px on an E-M10 Mark III) |
| Panasonic, Leica (RWL) | RW2, RWL | the preview (1920 px on a GF5) |
| Pentax | PEF, DNG | the preview, full size on recent bodies |
| Hasselblad | 3FR | the preview (3888 px on a CFV 100C); early digital backs keep only a small thumbnail |
| Leica, Ricoh, DJI, phones, Insta360 | DNG | the preview, or the sensor data when there is none |

JPEG photos are used as they are. HEIF photos (HIF, HEIC) are backed up but have no pictures yet. A camera's preview sets the largest export from
it. Files from a camera not listed here are still backed up and verified; they just have no
pictures.

### Cameras that plug in as a drive, and cards in a reader

The **Insta360 Ace Pro 2**, in its U-Disk mode, shows up as a drive rather than as a camera.
DoubleTake recognises it and reads it like a camera: from its DCIM folder only, never
writing to it, and never offering it as the second copy or for exports. Set What to copy
to RAW only to take just its DNG photos.

**A camera's card in a card reader**, or in the tablet's own card slot, is read the same
way. Any card or drive with a DCIM folder is a camera's card: it shows as **Camera card**
(with its label, such as NIKON D850, when the camera set one), is backed up like a camera,
and is never offered as Copy 2 or to be prepared. DoubleTake refuses to erase it even if
asked. A reader is often much faster than the camera's own USB, as with the Ace Pro 2.
Photos are recognised whichever way they come: a card backed up through the camera and
later put in a reader is not copied again. There is no battery to show for a card.

### Batteries

The top bar shows the camera's battery, next to the camera icon, and each of the tablet's
batteries, next to the tablet icon (the 7220 has two bays).
Each is an upright icon filled to its level, with no numbers:

| Level | Icon |
|---|---|
| above 30% | green |
| 30% to 20% | amber |
| below 20% | red |
| 5% or below | red, flashing (a steady red outline when the system is set to reduce motion) |

Tap either group for Settings, Device, Batteries, which gives each battery's exact level,
what it is doing, its serial number (or, when the separate Battery Drain tool has given
the pack an ID, that ID and its note), and its health: "Reports 94% of new · Excellent ·
212 cycles". The word: **Excellent** 90% and up, **Good** 80–89%, **Fair** 60–79%,
**Replace** below 60%. The percentage is the battery's own estimate; it can read low until
the battery has been run right down and charged to full once. Batteries that do not count
their cycles leave the cycles out. When a battery does not report its power use, the time
left is worked out from how fast its charge is falling.

**Swap** appears next to the camera's battery at 5% or below, and next to the tablet's when
one of its batteries is at 10% or below while another still has charge. On a tablet with
two batteries the copy carries on while you swap the empty one.

**Below 10%, DoubleTake will not start a copy**:

- A backup does not start with the camera at 10% or below. Charge it or swap in a fresh
  battery, then tap Start.
- Nor with the tablet at 10% or below when it is not on its charger. Plug it in to start.
- If the camera gets to 10% during a backup, the copy stops cleanly after the photo it is
  on. Every photo copied so far is verified and kept. Swap the battery, plug the camera in
  again, and tap **Continue backup**: it carries on where it stopped. The same happens if
  the tablet gets to 10% off its charger.

### NAS

DoubleTake's built-in NAS shares `~/Pictures/DoubleTake` with your editing workstation, so any
photo app that imports from a network folder can bring the photos straight in: dock the tablet
at home, or plug a cable straight in (FSDC), open the share, import.

- **Read-only.** Nothing on the computer can change or delete the tablet's photos. Importing
  only reads them. Clearing shoots stays on the tablet.
- **Its own login.** Settings, NAS, Login: a username and password for the share only.
  That login cannot sign in to the tablet itself.
- **Connecting:** use the tablet's name (its host name), shown in Settings, NAS,
  Connect from a computer, along with its addresses:
  - Mac: Finder, Go, Connect to Server, `smb://<tablet-name>.local`. The tablet also
    shows up in Finder's sidebar.
  - Windows: type `\\<tablet-name>\DoubleTake` in File Explorer's address bar.
  - Linux: Files, Other Locations, `smb://<tablet-name>.local/DoubleTake`.
  Only the `DoubleTake` share is offered; Samba's built-in home-folder and printer
  shares are switched off.
- **SFTP**, for FTP-style apps such as Cyberduck, Transmit or FileZilla: switch it on in
  the same place, then connect to `sftp://<username>@<address>:2222`. Also read-only,
  and it shows only the photos.
- **Allowed on:** the share can be seen only on the cable, the tablet's hotspot, and the
  Wi-Fi networks trusted in the list. Anywhere else the firewall keeps it closed, even
  when the app is not running. Only password-protected networks can be trusted, because
  an open network can be imitated by anyone. Switch the cable off if you plug into a
  hotel or office port.
- **Saved Wi-Fi networks** are listed with what each is set to; **Change** explains and
  sets it:
  - **Visiting:** the NAS stays closed; forgotten after 7 days without connecting (a
    coffee shop, the airport). New networks start here.
  - **Keep:** the NAS stays closed; kept until you forget it (a friend's Wi-Fi).
  - **Trust for a week:** the NAS opens; forgotten, with its trust, after 7 days without
    connecting (a hotel, a client's office).
  - **Trust always:** the NAS opens; kept (home, your phone's hotspot).
  - **Forget now** removes a network and its password at once.
  The 7 days count from the last time the tablet was connected, so a week at one hotel
  never runs out, and the network in use is never forgotten. A forgotten network is
  joined again in Settings › Network, with its password.
- **The icon on a Mac:** a Mac shows the share with DoubleTake's own icon. If one shows a
  plain server icon instead (an older connection: eject it and connect again), make an alias of the share on the desktop (Option
  and Command while dragging it), open Get Info on the alias and paste the icon onto the
  small icon at its top left.
- **The NAS tile** on the home screen shows whether it is on, which computers are
  connected, the file being read now and how fast.

Over the dock's cable, expect roughly 70 to 110 MB/s. Over the hotspot it is much
slower, which is fine for a few selects in the field.

Setup does the one-time part with your password: it installs Samba, opens the share
and SFTP in the firewall's trusted zones only, sets SELinux to let Samba read the
photos, and installs a small helper (`/usr/local/libexec/doubletake-helper`) that
the screens may run without a password. The helper does a short fixed list of jobs
and checks everything it is given. The NAS stays off until it is switched on.

### Bluetooth

For a keyboard, a mouse or the like. Switch it on, tap Look for devices with yours in
pairing mode, then Pair. A keyboard may show a number to type on it; the screen says so.
Paired devices can be connected, disconnected or removed. The camera is not paired here:
cameras use Bluetooth only for remote control and small previews, and photos come over USB.

### Device

- **Exit to the desktop:** closes the screens, after asking. Anything part-way is picked
  up again next time. Start them again from the app list, or with `doubletake gui`.
  Not shown in DoubleTake only, where there is no desktop to exit to.
- **DoubleTake password:** a password for DoubleTake alone, separate from the tablet's
  own. Once set, it is asked for Maintenance mode, Exit, switching DoubleTake only off,
  and Format, Reset settings and Erase everything; nothing else asks for it. It needs at
  least 10 characters and is checked against common passwords; a few words with spaces is
  easy to type on the screen keyboard and hard to guess. After five wrong tries, each next
  try waits longer, from 30 seconds up to 15 minutes, even after a restart. Changing it, or
  choosing **No password** (with a warning), asks for the current one.
  If it is lost or forgotten, see [The DoubleTake password](#the-doubletake-password) below.
- **DoubleTake only:** from the next login, the tablet runs GNOME Kiosk instead of the
  desktop: DoubleTake full screen, with no top bar, app list or windows behind it. If
  Firefox ever closes or crashes, the screens open again by themselves. Together with
  Start at power-on, the tablet goes from the power button straight to the home screen.
  After switching it on, it offers to log out so it starts at once. Files and Terminal
  are hidden while it is on. Setup installs the kiosk session (`gnome-kiosk` and
  `gnome-kiosk-script-session`); the switch stays greyed out until it is there.
- **Maintenance mode** (in DoubleTake only): logs out to the plain desktop for one visit,
  for upgrades and settings. On the way, the screen lists each step as it is done, with a
  green OK: Copy 2 stopped at a safe point, the records saved, the next login switched to
  the desktop. The list holds for a few seconds once everything is done. The screen then
  goes black for 20 seconds or so while the desktop starts: that is normal. DoubleTake stays closed there; the wallpaper and a
  notification say it is maintenance mode, and the dock has a **Restart to DoubleTake**
  button. DoubleTake only stays on, so restarting, or simply logging out, returns to
  DoubleTake, and the desktop's own wallpaper is put back. Use it before upgrading,
  because setup.sh runs in a terminal. The DoubleTake icon in the app list still opens
  the screens on the desktop if you want them.
- **Cards and drives in DoubleTake only** are opened by DoubleTake itself, since
  there is no desktop to do it.
- **Restart, Shut down:** after asking. Not while a backup from the camera is running;
  the second copy is stopped at a safe point first and carries on after the next start.
  The steps are listed on the screen as they are done, as for Maintenance mode.
- **Tablet status:** the same panel as the 7220's P3 key (see
  [The tablet's own keys](#the-tablets-own-keys-dell-latitude-7220)).
- **Screen flicker fix** (Intel graphics only): some Intel screens flicker on Linux. The
  usual causes are two power savings in the graphics driver: Panel Self Refresh, and the
  display's deep idle states. On the 7220 it took both. Switching this on turns both off
  for every kernel, the Maintenance entry in the boot menu included (it adds
  `i915.enable_psr=0 i915.enable_dc=0` to the kernel's settings, and nothing else). It
  costs a little battery. It takes effect after a restart, which it offers, and asks for
  the DoubleTake password. Switching it off puts the system's own choice back. By hand,
  the same is `sudo grubby --update-kernel=ALL --args="i915.enable_psr=0 i915.enable_dc=0"`
  (and `--remove-args` to undo); `cat /proc/cmdline` shows whether it is in use. If
  Panel Self Refresh alone is enough on a tablet, set just that one by hand.
- **About:** the version, the tablet, its processor, memory and drive, **Copy 2** (the card
  or drive as it describes itself: maker, model, size, the month a microSD card was made,
  a USB drive's link speed; then exFAT and its name), the system, the camera and image
  libraries, and the three folders.
- **Start at power-on:** the tablet logs in by itself, with no password, and opens
  DoubleTake full screen. The screen does not lock or go dark. Switching it off puts the
  login password, the lock screen and the desktop's own blanking settings back. The NAS
  keeps its own login either way.
- **Memory card, Format:** erases the microSD card and starts it again as an empty
  second copy (exFAT). It says first how many photos on it are not yet imported
  and whether it holds files that are not the app's. The camera's cards are formatted
  in the camera, as always.
- **Reset settings:** every setting back to how it came, and the NAS switched off with
  its login removed. Photos and records stay, and so does where they are kept.
- **Erase everything:** every photo and record on the tablet, and the settings. While
  any shoot is not marked as imported, it asks you to type ERASE. The
  microSD card and the camera's cards are left as they are.

The settings are saved to `~/.config/doubletake/config.json`.

### Updates

Updates are looked for only in Maintenance mode, when the desktop is up and DoubleTake is
closed, so nothing is ever being copied while packages change. In the field nothing is
looked for.

- At a Maintenance visit, when the tablet is due a look (every 30 days, or every 60 or
  90: Settings, Device, Updates), a terminal opens, a third larger than usual, and asks
  **Check for updates now?**
- **Off:** nothing is looked for at a Maintenance visit, not even security fixes. Keep the
  tablet up to date yourself, with `doubletake update` in a terminal.
- It looks for the system's own updates (Rocky, Red Hat or Fedora) and says how many are
  waiting, how many are security fixes, and whether there is a new kernel. **Install them
  now?** asks for the tablet's password and installs them.
- It looks for a newer DoubleTake on GitHub. If there is one, it downloads the package for
  this system and install.sh into `~/Downloads/DoubleTake-<version>`, checks them against
  the release's checksums, and installs it. Photos, records and settings are kept.
- When something needs it (a new kernel, or a new DoubleTake), it offers a restart, which
  comes up in DoubleTake.
- A security fix waiting opens the terminal at any Maintenance visit, whatever the 30 or
  60 days.
- Any time, in a terminal: `doubletake update`.

### The tablet's own keys

DoubleTake knows the buttons on three tablets. Each does one job, whatever is on the screen,
and none of them leaves DoubleTake: Maintenance mode is in Settings, Device, behind the
DoubleTake password, and never on a key. Each press is one tap, however long it is held.

| Button | Dell Latitude 7220 | Dell Latitude 7212 | Panasonic FZ-M1 |
| --- | --- | --- | --- |
| **P1** | One-touch backup | One-touch backup | (none: use Unattended backup) |
| **P2** / **A** | Red screens (night vision) | Red screens | **A**: red screens (see below) |
| **P3** | The tablet's status | The tablet's status | (none: Settings, Device, Tablet status) |
| **Windows** | (none) | Home screen | Home screen |
| **Rotate** | (none) | Screen brightness | Screen brightness |
| **Volume** | Volume | Volume | Volume (the Up and Down buttons) |
| **Brightness** | Brightness | (none) | (none) |

- **P1, one-touch backup:** with the camera plugged in, the new photos are backed up at
  once, just as with Back up on the screen, and the screen shows it as usual. The beeps
  follow it: one at the start, two when done, three low ones if it cannot start or needs
  a look. Pressing P1 again during a backup does nothing, so a second press is harmless.
  P1 works whenever the screen is on; a sleeping tablet is woken with the power button.
- **P2 (or A), red:** the screens turn red on black, keeping your night vision: Cockpit Red
  in the Cockpit look, Night Red in the Classic one. Again, and the theme you had comes back.
- **P3, the tablet's status:** a panel over whatever is on the screen: DoubleTake's
  version and the system, the number of shoots and photos, the space the photos take on
  Copy 1 and Copy 2 and the space free on each, and each battery's charge, whether it is
  charging, its health (what it holds now against when it was new) and its charge
  cycles, with the time left at the rate it is going. A tap anywhere, or P3 again, closes
  it. On any tablet, Settings, Device, **Tablet status** shows the same panel.
- **Windows, Home:** back to the Home screen from anywhere, like «.
- **Rotate, brightness:** the screen's own rotation-lock button steps the brightness 25%
  at a time, up to full and back down again (25, 50, 75, 100, 75, 50, 25...), never to
  black. The screens stay the way up they are.

**The Panasonic FZ-M1's A button needs one setting first.** Out of the box, the A button
talks only to Panasonic's own Windows software, and nothing reaches Linux. Its Setup
Utility has one other choice that Linux can see, Ctrl+Alt+Del, and DoubleTake reads that as
the A button:

1. Turn the tablet on and open its Setup Utility: F2 on a keyboard while the Panasonic
   logo shows (with no keyboard, the tablet's buttons stand in for F2 at that moment).
2. **Main, Tablet Button Configuration, A Button:** choose **Ctrl+Alt+Del**.
3. Save and exit (F10).

Ctrl+Alt+Del usually means restart, so on the FZ-M1 DoubleTake switches that meaning off:
the install stops the system restarting for it (at a text screen, or pressed 7 times in a
row), and Start at power-on stops the desktop's Log Out box. A press is read from the
tablet's own buttons only, never from a keyboard plugged in, so Ctrl+Alt+Del typed on a
keyboard is not night mode. In Maintenance mode's desktop, the Windows and rotate buttons
open the desktop's Activities, as on any GNOME desktop.

The volume and brightness keys work in DoubleTake only too (the kiosk session has no
handler of its own for them): the screens pass them on, and a small bar shows the level
for a moment. Volume never goes above 100%, and brightness never down to black.


### Screenshots

The screens cannot take a screenshot themselves: the session that runs DoubleTake only has
no Print Screen. In Maintenance mode, open a terminal and run `doubletake gui --window`,
press **F11** to make Firefox full screen, then **Shift + Print Screen**. The pictures go
to Pictures, Screenshots. Restart the tablet to go back to DoubleTake.

## Commands

| Command | What it does |
| --- | --- |
| `doubletake gui` | Opens the touch screens, full screen (`--window` for a window, `--limit 50` for short tests) |
| `doubletake doctor` | Checks the tablet, the camera library and the camera |
| `doubletake camera` | Shows the camera and what is new on its card |
| `doubletake speedtest` | Measures how fast the camera hands over files |
| `doubletake backup` | Copies and verifies new photos, then makes the second copy |
| `doubletake card` | Shows the card used for the second copy |
| `doubletake card use` | Uses the inserted card, for example after saying no earlier |
| `doubletake card ignore` | Stops using the inserted card. Nothing on it is changed |
| `doubletake mirror` | Brings the second copy up to date |
| `doubletake shoots` | Lists shoots, with how many files are in the second copy |
| `doubletake verify [shoot]` | Re-checks shoots on the tablet against their checksums |
| `doubletake verify --card` | Re-checks the second copy on the card |
| `doubletake config` | Shows the settings in use and where the settings file is |

Useful options for `backup`:

- `--name Airshow` names the shoot
- `--limit 20` copies at most 20 files
- `--all` copies every photo on the card, not only new ones
- `--date 2026-10-11` sets the date in the folder name (default: today)
- `--source dir:/some/folder` backs up from a folder, for testing without the camera

## Where things go

    ~/Pictures/DoubleTake/
      2026_1011_airshow_01/
        DSC_4821.NEF
        manifest.json            the backup report for this shoot

    ~/Documents/DoubleTake/
      ledger.sqlite              the record of what has been backed up
      logs/                      one log per backup, the last 20 kept
      previews/                  thumbnails and screen-size pictures for the viewer

On the microSD card, the same layout inside one folder. Anything else on the card is
left alone.

    <card>/DoubleTake/
      2026_1011_airshow_01/
        DSC_4821.NEF
        manifest.json
      .doubletake/card.json      marks the card, so it is recognised next time

Settings live in `~/.config/doubletake/config.json`:

| Setting | Default | Meaning |
| --- | --- | --- |
| `library` | `~/Pictures/DoubleTake` | Where shoots are stored |
| `data_dir` | `~/Documents/DoubleTake` | Where the records are kept |
| `download_method` | `auto` | `auto`, `chunked` or `whole` (see `speedtest`) |
| `chunk_mb` | `8` | Size of each read when reading in pieces |
| `second_copy` | `auto` | `auto` uses a card found in the tablet, `off` switches the second copy off, a folder path uses that folder |
| `second_copy_folder` | `DoubleTake` | The app's folder on the card |
| `theme` | `daylight` | `daylight`, `slate`, `night` or `nightred` |
| `port` | `8765` | Port the screens are served on, to this tablet only |
| `hotspot_name` | `DoubleTake` | Name of the tablet's own Wi-Fi network |
| `hotspot_password` | made at first use | Its password, at least 8 characters |
| `nas_cable` | `true` | The NAS may be seen on a network cable |
| `nas_hotspot` | `true` | The NAS may be seen on the tablet's hotspot |
| `nas_trusted` | none | Wi-Fi networks, by name, where the NAS may be seen |
| `nas_kept` | none | Wi-Fi networks, by name, kept for good (Keep, Trust always); the others are forgotten after 7 days unused |

## Undo

Installed from the package: `sudo dnf remove doubletake`, then
`systemctl --user unmask gvfs-gphoto2-volume-monitor.service`.

Installed by setup.sh:

    sudo /usr/local/libexec/doubletake-helper reset     # NAS off, its login and automatic login removed
    sudo rm /usr/local/libexec/doubletake-helper /etc/sudoers.d/doubletake
    rm ~/.local/bin/doubletake
    rm -f ~/.local/share/applications/doubletake.desktop ~/.config/autostart/doubletake.desktop
    rm -r ~/.local/share/doubletake ~/DoubleTake
    systemctl --user unmask gvfs-gphoto2-volume-monitor.service

Your photos in `~/Pictures/DoubleTake` and the records in `~/Documents/DoubleTake`
are left alone.

