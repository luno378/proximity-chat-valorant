; Installateur de Proximity Chat (Inno Setup 6). Lancer installateur/construire.ps1 plutôt que directement.
; Installation pour l'utilisateur seul (dans son dossier) : pas besoin d'être administrateur.

#define Version "1.0.10"

[Setup]
AppId={{8C2F6E8B-5D3A-4F7E-9B1C-2A7D4E6F8A10}
AppName=Proximity Chat
AppVersion={#Version}
AppVerName=Proximity Chat {#Version}
AppPublisher=Proximity Chat (projet open source)
AppPublisherURL=https://github.com/rooky378/proximity-chat-valorant
AppSupportURL=https://github.com/rooky378/proximity-chat-valorant/issues
DefaultDirName={autopf}\Proximity Chat
DefaultGroupName=Proximity Chat
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=ProximityChat-Setup
SetupIconFile=icone.ico
UninstallDisplayIcon={app}\ProximityChat.exe
UninstallDisplayName=Proximity Chat
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; force : le logiciel n'a pas de fenêtre à lui (elle est dans Edge), Windows ne sait donc pas lui demander
; de se fermer. Sans « force », l'installation silencieuse s'annulait toute seule (mise à jour ratée).
CloseApplications=force
VersionInfoVersion={#Version}
VersionInfoDescription=Installateur de Proximity Chat
VersionInfoProductName=Proximity Chat
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "bureau"; Description: "Créer un raccourci sur le Bureau"

[Files]
Source: "..\build\pyinstaller\ProximityChat\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Proximity Chat"; Filename: "{app}\ProximityChat.exe"
Name: "{autodesktop}\Proximity Chat"; Filename: "{app}\ProximityChat.exe"; Tasks: bureau

[Run]
Filename: "{app}\ProximityChat.exe"; Description: "Lancer Proximity Chat maintenant"; Flags: nowait postinstall skipifsilent
; Mise à jour depuis le logiciel (installation sans fenêtre, option /relancer=1) : on le rouvre tout seul
Filename: "{app}\ProximityChat.exe"; Flags: nowait; Check: RelancerApresMaj

[Code]
function RelancerApresMaj: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:relancer|0}') = '1');
end;

[UninstallDelete]
; Réglages et fenêtre du logiciel (rien d'autre n'est écrit ailleurs)
Type: filesandordirs; Name: "{userappdata}\ProximityChat"
