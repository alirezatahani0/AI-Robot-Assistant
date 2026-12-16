#pragma once

// The robot's link to the Eve server. The robot finds the server, opens one
// WebSocket, says hello, and then carries touch, mic audio, face changes, and
// reply audio over that connection. main.cpp supplies the hooks.

#include <stddef.h>
#include <stdint.h>

struct EveLinkHooks {
  void (*face)(const char* state);                      // show listen / think / speak / idle
  void (*mic)(bool on);                                 // start or stop streaming the mic
  void (*play_begin)(uint32_t bytes);                   // reply audio is about to arrive
  void (*play_data)(const uint8_t* pcm, size_t len);    // int16 LE PCM, 16 kHz
  void (*play_end)();                                   // no more reply audio
  void (*lang)(const char* code);                       // language Eve speaks now, for example "fa"
  void (*lost)();                                       // the server link dropped after it was up
};

void eve_link_begin(const EveLinkHooks& hooks);
void eve_link_tick();                                   // call from loop()
bool eve_link_connected();                              // true once the server said hello_ok
void eve_link_send_touch();
void eve_link_send_mic(const int16_t* pcm, size_t samples);  // at most 1024 samples
void eve_link_send_play_done();
