// Platform layer: replaces DirectDraw / DirectInput / DirectSound / MCI / registry
// from the original Windows build with SDL2 (native + Emscripten).
#pragma once
#include <cstdint>
#include <string>
#include <vector>

constexpr int BASE_W = 640;        // the original 4:3 screen width
constexpr int MAX_SCREEN_H = 480;  // the original height
constexpr int MAX_SCREEN_W = 1120; // 21:9 at 480 lines

// ---- DirectInput key codes used by the game (DIK_*) ----
enum : int {
    DIK_ESCAPE = 0x01, DIK_BACK = 0x0E, DIK_RETURN = 0x1C, DIK_LCONTROL = 0x1D,
    DIK_SPACE = 0x39, DIK_NUMPADENTER = 0x9C, DIK_RCONTROL = 0x9D,
    DIK_UP = 0xC8, DIK_LEFT = 0xCB, DIK_RIGHT = 0xCD, DIK_DOWN = 0xD0,
};

// ---- Video: 8-bit indexed back buffer. Width is 640 (original) or wider in the
//      "expanded" widescreen modes; rows are packed (stride == w). Height is 480, except during
//      play in the Nintendo 3DS layout (a shorter field that shows bigger on the small screen).
struct Surface {
    int w = BASE_W;
    int h = MAX_SCREEN_H;
    bool halfRes = false;
    uint8_t px[MAX_SCREEN_W * MAX_SCREEN_H];
    int stride() const { return halfRes ? (w + 1) >> 1 : w; }
    int bufH() const { return halfRes ? (h + 1) >> 1 : h; }
};
Surface* DDGetBackBuffer();
int DDGetScreenWidth();                       // logical width of the play field
inline int DDGetScreenHeight() { return DDGetBackBuffer()->h; }
#define SCREEN_H (DDGetScreenHeight())        // logical height of the play field
inline int ScreenOX() { return (DDGetScreenWidth() - BASE_W) / 2; }  // offset of the 4:3 area
void FillBufferRect(Surface* s, uint8_t colorIndex);
void FadeOut(Surface* s, int percent);  // black curtain closing from top and bottom
const uint8_t* GetPalette();             // 256 * RGB
uint8_t PaletteMatch(uint32_t rgb);

// ---- Video options (port addition) ----
enum ScaleMode { SCALE_INTEGER = 0, SCALE_FIT, SCALE_STRETCH, SCALE_COUNT };
enum FilterMode { FILTER_NEAREST = 0, FILTER_LINEAR, FILTER_COUNT };
enum AspectMode { ASPECT_4_3 = 0, ASPECT_16_9, ASPECT_21_9, ASPECT_COUNT };
enum WideMode { WIDE_EXPANDED = 0, WIDE_BORDERS, WIDE_COUNT };
struct VideoConfig {
    int scale = SCALE_INTEGER;
    int filter = FILTER_NEAREST;
    int aspect = ASPECT_4_3;
    int wide = WIDE_EXPANDED;
    int fullscreen = 0;
    int musicVolume = 10;  // 0..10
    int sfxVolume = 10;    // 0..10
    int hires = 0;         // New 3DS / New 2DS XL: 800x240 top screen
    int zoom = 1;          // 3DS (defaults to 2): 1 = 3DS layout during play (shorter field, shown bigger), 0 = original,
                           // 2 = "3DS 2": same field, whole formation kept on it, closer to the pet
    int turbo = 0;  // original hidden "S" speed key; only enabled with --turbo (never saved)
    std::string language = "en";
};
VideoConfig& GetConfig();
void ConfigChanged();          // apply + save; logical width changes wait for the next screen
void ApplyPendingVideo();      // called by the game when a new screen starts
// Called right after ApplyPendingVideo when a new screen starts; gameplay = a level is starting.
// The 3DS uses it to switch the field to its compact layout during play.
void PlatformSetupScreen(bool gameplay);
// Called when a level starts (port). The 3DS layout gives boss levels the original field, which
// the top screen reaches with a camera pull-back. Returns true if the field size changed.
bool PlatformSetupLevel(bool boss);
// The game's HUD is shown on a second screen (3DS layout), so the play field doesn't draw it.
bool PlatformHudOnTouchScreen();
bool PlatformHasFullscreenOption();
// Fixed-size screen (Nintendo 3DS): the options menu hides SCALE, ASPECT RATIO and LANGUAGE.
bool PlatformFixedScreen();
// The screen has scale/filter/aspect choices. False on fixed panels (Miyoo): those rows are hidden.
bool PlatformHasVideoOptions();
// The console can switch its top screen to a high-resolution mode (New 3DS / New 2DS XL).
bool PlatformHasHiResOption();
// Stereoscopic 3D (Nintendo 3DS): OPTIONS gets a row that opens the platform's own 3D settings page.
bool PlatformHasStereoOptions();
void PlatformOpenStereoOptions();
std::string PlatformStereoSummary();  // the row's value
// Developer options (port): shown in OPTIONS only while the test mode is on (3DS: Konami code on
// the title menu; desktop: PETWINGS_DEV=1). Holds the layouts players don't get to pick.
bool PlatformDevMenu();
std::vector<std::string> ListLanguages();

// ---- Input (DirectInput emulation) ----
void DIUpdateInputState();
int DIGetKeyboardPressed(int dik);
int DIGetKeyjoyDirectionX();
int DIGetJoystickDirectionX(int which);
int DIGetJoystickDirectionPressed(int dir);
// buttons: 0 = any face button (fire/confirm, as in the original), 1 = B (back/delete), 2 = Start
int DIGetJoystickButtonPressed(int button);
bool PlatformHasGamepad();
void DIGetKeyboardBuffer(std::string& out);
void DIClearKeyboardBuffer();
void PlatformRequestTextEntry(int maxLen);  // touch devices: ask for name via native prompt

// ---- Sound ----
void SoundInit();
void SoundPlay(unsigned index);  // JSoundList::Play(index, 0)

// ---- Music (MCI sequencer replacement; pre-rendered OGG, looped) ----
void PlayMidi(int track);  // 1..3
void StopMidi();
void PauseMidi();
void ResumeMidi();

// ---- Shared ranking (web build talks to /api/ranking on the same server) ----
enum RankingStatus { RANKING_LOCAL = 0, RANKING_ONLINE, RANKING_OFFLINE };
void PlatformRankingRefresh();                       // async; calls ApplyRankingText() when it arrives
void PlatformRankingSubmit(const std::string& name, long potions, int episode, int level, bool cleared);
RankingStatus PlatformRankingStatus();

// ---- Misc ----
std::string DataPath(const std::string& rel);
bool FileExists(const std::string& path);
bool LoadFile(const std::string& path, std::vector<uint8_t>& out);
std::string StorageLoad(const char* key);
void StorageSave(const char* key, const std::string& value);
void PlatformQuit();
bool PlatformIsWeb();
