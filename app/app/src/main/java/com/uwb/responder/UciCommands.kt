package com.uwb.responder

/**
 * UCI command byte sequences for the NXP SR150 responder, transcribed from the
 * desktop PnP script `PnP/DS-TWR_Unicast_Responser.py`.
 *
 * Wire framing (host -> device) is "0x01 + 2-byte length + UCI frame"; the
 * device answers with raw UCI frames (4-byte header + payload), no 0x01 prefix.
 */
object UciCommands {

    /** Build a byte array from unsigned hex ints (so 0x80..0xFF work directly). */
    private fun b(vararg v: Int): ByteArray = ByteArray(v.size) { v[it].toByte() }

    // Session identifiers shared by several frames.
    val SESSION_ID = b(0x57, 0x04, 0x00, 0x00)
    val SESSION_HANDLE = b(0x01, 0x00, 0x00, 0x80)

    val INIT_BOARD_VARIANT = b(0x2E, 0x00, 0x00, 0x02, 0x73, 0x04)
    val RESET_DEVICE = b(0x20, 0x00, 0x00, 0x01, 0x00)
    val GET_DEVICE_INFO = b(0x20, 0x02, 0x00, 0x00)
    val GET_DEVICE_CAPABILITY = b(0x20, 0x03, 0x00, 0x00)

    val CORE_SET_CONFIG = b(
        0x20, 0x04, 0x00, 0x1C,
        0x06,                                     // number of parameters
        0x01, 0x01, 0x01,                         // LOW_POWER_MODE
        0xE4, 0x02, 0x01, 0x00,                   // DPD_WAKEUP_SRC
        0xE4, 0x03, 0x01, 0x14,                   // WTX_COUNT_CONFIG
        0xE4, 0x04, 0x02, 0xF4, 0x01,             // DPD_ENTRY_TIMEOUT
        0xE4, 0x28, 0x04, 0x2F, 0x2F, 0x2F, 0x00, // TX_PULSE_SHAPE_CONFIG
        0xE4, 0x33, 0x01, 0x01                    // NXP_EXTENDED_NTF_CONFIG
    )

    val CORE_SET_ANTENNAS_DEFINE = b(
        0x20, 0x04, 0x00, 0x40,
        0x03,                                     // number of parameters
        0xE4, 0x61, 0x10, 0x03,                   // ANTENNA_TX_IDX_DEFINE
        0x01, 0x05, 0x00, 0x00, 0x00,
        0x02, 0x05, 0x00, 0x01, 0x00,
        0x03, 0x05, 0x00, 0x05, 0x00,
        0xE4, 0x60, 0x19, 0x04,                   // ANTENNA_RX_IDX_DEFINE
        0x01, 0x01, 0x02, 0x00, 0x01, 0x00,
        0x02, 0x01, 0x02, 0x00, 0x02, 0x00,
        0x03, 0x02, 0x01, 0x00, 0x01, 0x00,
        0x04, 0x02, 0x01, 0x00, 0x00, 0x00,
        0xE4, 0x62, 0x0D, 0x02,                   // ANTENNAS_RX_PAIR_DEFINE
        0x01, 0x02, 0x03, 0x00, 0x00, 0x00,
        0x02, 0x01, 0x03, 0x00, 0x00, 0x00
    )

    val CORE_SET_PDOA_CALIB_TABLE_DEFINE = b(
        0x20, 0x04, 0x00, 0x06,
        0x01,
        0xE4, 0x46, 0x02,
        0x0C,                                     // calibration step size (12 deg)
        0x0B                                      // number of steps (11)
    )

    val SET_CALIBRATION_TX_POWER_CH5 = b(
        0x2F, 0x21, 0x00, 0x0E,
        0x05, 0x04, 0x0B, 0x02,                   // channel / calib id / len / entries
        0x01, 0x03, 0x00, 0x17, 0x00,             // TX id 0x01
        0x03, 0x00, 0x00, 0x18, 0x00              // TX id 0x03
    )

    val SET_CALIBRATION_TX_POWER_CH9 = b(
        0x2F, 0x21, 0x00, 0x0E,
        0x09, 0x04, 0x0B, 0x02,
        0x01, 0x03, 0x00, 0x17, 0x00,
        0x03, 0x00, 0x00, 0x18, 0x00
    )

    val SET_CALIBRATION_RF_CLK_ACCURACY_CALIB_CH9 = b(
        0x2F, 0x21, 0x00, 0x0A,
        0x09, 0x01, 0x07, 0x03,                   // channel / calib id / len / entries
        0x11, 0x00,                               // CAP1
        0x11, 0x00,                               // CAP2
        0x21, 0x00                                // GM current control
    )

    val SET_CALIBRATION_RX_ANT_DELAY_CALIB_CH5 = b(
        0x2F, 0x21, 0x00, 0x10,
        0x05, 0x02, 0x0D, 0x04,
        0x01, 0x10, 0x3B,
        0x02, 0x10, 0x3B,
        0x03, 0x10, 0x3B,
        0x04, 0x10, 0x3B
    )

    val SET_CALIBRATION_RX_ANT_DELAY_CALIB_CH9 = b(
        0x2F, 0x21, 0x00, 0x10,
        0x09, 0x02, 0x0D, 0x04,
        0x01, 0x20, 0x3B,
        0x02, 0x20, 0x3B,
        0x03, 0x20, 0x3B,
        0x04, 0x20, 0x3B
    )

    val SET_CALIBRATION_PDOA_OFFSET_CALIB_CH5 = b(
        0x2F, 0x21, 0x00, 0x0A,
        0x05, 0x03, 0x07, 0x02,
        0x01, 0x00, 0x00,
        0x02, 0x00, 0x00
    )

    val SET_CALIBRATION_PDOA_OFFSET_CALIB_CH9 = b(
        0x2F, 0x21, 0x00, 0x0A,
        0x09, 0x03, 0x07, 0x02,
        0x01, 0x00, 0x00,
        0x02, 0x00, 0x00
    )

    val SET_CALIBRATION_AOA_THRESHOLD_PDOA_CH5 = b(
        0x2F, 0x21, 0x00, 0x0A,
        0x05, 0x66, 0x07, 0x02,
        0x01, 0x00, 0x00,
        0x02, 0x00, 0x00
    )

    val SET_CALIBRATION_AOA_THRESHOLD_PDOA_CH9 = b(
        0x2F, 0x21, 0x00, 0x0A,
        0x09, 0x66, 0x07, 0x02,
        0x01, 0x00, 0x00,
        0x02, 0x00, 0x00
    )

    val SET_CALIBRATION_PDOA_MANUFACT_ZERO_OFFSET_CALIB_CH5 = b(
        0x2F, 0x21, 0x00, 0x0A,
        0x05, 0x65, 0x07, 0x02,
        0x01, 0x00, 0x00,
        0x02, 0x00, 0x00
    )

    val SET_CALIBRATION_PDOA_MANUFACT_ZERO_OFFSET_CALIB_CH9 = b(
        0x2F, 0x21, 0x00, 0x0A,
        0x09, 0x65, 0x07, 0x02,
        0x01, 0x00, 0x00,
        0x02, 0x00, 0x00
    )

    val SESSION_INIT_RANGING = b(0x21, 0x00, 0x00, 0x05) + SESSION_ID + b(0x00)

    val SESSION_SET_VENDOR_APP_CONFIG_NXP = b(0x2F, 0x00, 0x00, 0x21) + SESSION_HANDLE + b(
        0x08,                                     // number of vendor app configs
        0x02, 0x02, 0x01, 0x01,                   // ANTENNAS_CONFIGURATION_TX
        0x03, 0x04, 0x01, 0x02, 0x01, 0x02,       // ANTENNAS_CONFIGURATION_RX (pair 0x01 & 0x02)
        0x30, 0x01, 0x00,                         // CIR_LOG_NTF
        0x65, 0x01, 0x00,                         // TX_POWER_DELTA_FCC
        0x7B, 0x01, 0x00,                         // RFRAME_LOG_NTF
        0x7F, 0x01, 0x01,                         // TX_ADAPTIVE_PAYLOAD_POWER
        0x80, 0x01, 0x01,                         // SWAP_ANTENNA_PAIR_3D_AOA
        0x8A, 0x01, 0x01                          // ALIRO_CONTROLEE_EXTENSIONS
    )

    val SESSION_SET_APP_CONFIG = b(0x21, 0x03, 0x00, 0x5D) + SESSION_HANDLE + b(
        0x1B,                                     // number of parameters
        0x01, 0x01, 0x02,                         // RANGING_ROUND_USAGE
        0x02, 0x01, 0x00,                         // STS_CONFIG
        0x03, 0x01, 0x00,                         // MULTI_NODE_MODE
        0x04, 0x01, 0x09,                         // CHANNEL_NUMBER
        0x05, 0x01, 0x01,                         // NUMBER_OF_CONTROLEES
        0x08, 0x02, 0x60, 0x09,                   // SLOT_DURATION (2400 rtsu)
        0x09, 0x04, 0x6C, 0x00, 0x00, 0x00,       // RANGING_INTERVAL (108 ms)
        0x0B, 0x01, 0x00,                         // MAC_FCS_TYPE
        0x0C, 0x01, 0x03,                         // RANGING_ROUND_CONTROL
        0x0D, 0x01, 0x01,                         // AOA_RESULT_REQ
        0x0E, 0x01, 0x01,                         // RANGE_DATA_NTF_CONFIG
        0x0F, 0x02, 0x00, 0x00,                   // RANGE_DATA_NTF_PROXIMITY_NEAR
        0x10, 0x02, 0xFF, 0x00,                   // RANGE_DATA_NTF_PROXIMITY_FAR
        0x12, 0x01, 0x03,                         // RFRAME_CONFIG
        0x13, 0x01, 0x01,                         // RSSI_REPORTING
        0x14, 0x01, 0x0A,                         // PREAMBLE_CODE_INDEX
        0x15, 0x01, 0x00,                         // SFD_ID
        0x16, 0x01, 0x00,                         // PSDU_DATA_RATE
        0x17, 0x01, 0x01,                         // PREAMBLE_DURATION
        0x1A, 0x01, 0x01,                         // RANGING_TIME_STRUCT
        0x1B, 0x01, 0x12,                         // SLOTS_PER_RR
        0x1F, 0x01, 0x00,                         // PRF_MODE (0x00 BPRF)
        0x22, 0x01, 0x01,                         // SCHEDULED_MODE
        0x26, 0x01, 0x00,                         // MAC_ADDRESS_MODE
        0x29, 0x01, 0x01,                         // NUMBER_OF_STS_SEGMENTS
        0x2A, 0x02, 0x00, 0x00,                   // MAX_RR_RETRY
        0x2E, 0x01, 0x07                          // RESULT_REPORT_CONFIG
    )

    val SESSION_SET_RESPONDER_CONFIG = b(0x21, 0x03, 0x00, 0x13) + SESSION_HANDLE + b(
        0x04,                                     // number of parameters
        0x00, 0x01, 0x00,                         // DEVICE_TYPE: Controlee
        0x06, 0x02, 0x01, 0x00,                   // DEVICE_MAC_ADDRESS: 0x0001
        0x07, 0x02, 0x00, 0x00,                   // DST_MAC_ADDRESS: 0x0000
        0x11, 0x01, 0x00                          // DEVICE_ROLE: Responder
    )

    val RANGE_START = b(0x22, 0x00, 0x00, 0x04) + SESSION_HANDLE

    /**
     * Build the AoA antenna PDoA calibration frame for one RX pair.
     *
     * The desktop script keeps `AOA_CALIB_USE_THEORY = False`, so the 242-byte
     * table is the all-zero template the firmware accepts (a derived table was
     * rejected at session level). pairId 0x01 = horizontal (azimuth), 0x02 =
     * vertical (elevation).
     */
    fun buildAoaCalibFrame(pairId: Int, channel: Int = 0x09): ByteArray {
        val data = ByteArray(242)                 // 11x11 grid * 2 bytes, all zero
        val body = ByteArray(5 + data.size)       // 247 bytes total payload
        body[0] = channel.toByte()                // channel id
        body[1] = 0x62                            // AOA_ANTENNAS_PDOA_CALIB
        body[2] = 0xF4.toByte()                   // calib payload length (244)
        body[3] = 0x01                            // number of parameters
        body[4] = pairId.toByte()                 // RX pair id
        System.arraycopy(data, 0, body, 5, data.size)

        val frame = ByteArray(4 + body.size)
        frame[0] = 0x2F
        frame[1] = 0x21
        frame[2] = 0x00
        frame[3] = body.size.toByte()             // 0xF7 = 247
        System.arraycopy(body, 0, frame, 4, body.size)
        return frame
    }

    /** A named command in the responder configuration order. */
    data class UciCommand(val name: String, val bytes: ByteArray)

    /** The exact command order the desktop responder script queues up. */
    fun responderSequence(): List<UciCommand> = listOf(
        UciCommand("INIT_BOARD_VARIANT", INIT_BOARD_VARIANT),
        UciCommand("RESET_DEVICE", RESET_DEVICE),
        UciCommand("GET_DEVICE_INFO", GET_DEVICE_INFO),
        UciCommand("GET_DEVICE_CAPABILITY", GET_DEVICE_CAPABILITY),
        UciCommand("CORE_SET_CONFIG", CORE_SET_CONFIG),
        UciCommand("CORE_SET_ANTENNAS_DEFINE", CORE_SET_ANTENNAS_DEFINE),
        UciCommand("CORE_SET_PDOA_CALIB_TABLE_DEFINE", CORE_SET_PDOA_CALIB_TABLE_DEFINE),
        UciCommand("SET_CALIBRATION_TX_POWER_CH5", SET_CALIBRATION_TX_POWER_CH5),
        UciCommand("SET_CALIBRATION_TX_POWER_CH9", SET_CALIBRATION_TX_POWER_CH9),
        UciCommand("SET_CALIBRATION_RF_CLK_ACCURACY_CALIB_CH9", SET_CALIBRATION_RF_CLK_ACCURACY_CALIB_CH9),
        UciCommand("SET_CALIBRATION_RX_ANT_DELAY_CALIB_CH5", SET_CALIBRATION_RX_ANT_DELAY_CALIB_CH5),
        UciCommand("SET_CALIBRATION_RX_ANT_DELAY_CALIB_CH9", SET_CALIBRATION_RX_ANT_DELAY_CALIB_CH9),
        UciCommand("SET_CALIBRATION_AOA_PDOA_CALIB_PAIR1_CH9", buildAoaCalibFrame(0x01)),
        UciCommand("SET_CALIBRATION_AOA_PDOA_CALIB_PAIR2_CH9", buildAoaCalibFrame(0x02)),
        UciCommand("SET_CALIBRATION_PDOA_OFFSET_CALIB_CH5", SET_CALIBRATION_PDOA_OFFSET_CALIB_CH5),
        UciCommand("SET_CALIBRATION_PDOA_OFFSET_CALIB_CH9", SET_CALIBRATION_PDOA_OFFSET_CALIB_CH9),
        UciCommand("SET_CALIBRATION_AOA_THRESHOLD_PDOA_CH5", SET_CALIBRATION_AOA_THRESHOLD_PDOA_CH5),
        UciCommand("SET_CALIBRATION_AOA_THRESHOLD_PDOA_CH9", SET_CALIBRATION_AOA_THRESHOLD_PDOA_CH9),
        UciCommand("SET_CALIBRATION_PDOA_MANUFACT_ZERO_OFFSET_CH5", SET_CALIBRATION_PDOA_MANUFACT_ZERO_OFFSET_CALIB_CH5),
        UciCommand("SET_CALIBRATION_PDOA_MANUFACT_ZERO_OFFSET_CH9", SET_CALIBRATION_PDOA_MANUFACT_ZERO_OFFSET_CALIB_CH9),
        UciCommand("SESSION_INIT_RANGING", SESSION_INIT_RANGING),
        UciCommand("SESSION_SET_VENDOR_APP_CONFIG_NXP", SESSION_SET_VENDOR_APP_CONFIG_NXP),
        UciCommand("SESSION_SET_APP_CONFIG", SESSION_SET_APP_CONFIG),
        UciCommand("SESSION_SET_RESPONDER_CONFIG", SESSION_SET_RESPONDER_CONFIG),
        UciCommand("RANGE_START", RANGE_START),
    )
}
