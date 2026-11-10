#!/bin/perl

# 
# Copyright 2021 NXP
# 
# All rights are reserved. Reproduction in whole or in part is
# prohibited without the written consent of the copyright owner.
# NXP reserves the right to make changes without notice at any time.
# NXP makes no warranty; expressed; implied or statutory; including but
# not limited to any implied warranty of merchantability or fitness for any
# particular purpose; or that the use will not infringe any third party patent;
# copyright or trademark. NXP must not be liable for any loss or damage
# arising from its use.
# 

use strict;
use warnings;

# Add ANSI module for Perl on Windows
eval "use Win32::Console::ANSI" if ($^O eq "MSWin32");

# Exit when press Ctlc-C
use sigtrap qw/handler signal_handler normal-signals/;


#########################################################################################
# Global variables
#########################################################################################
my $this = "viki.pl";
my $date_version = "October 19th 2021 - v11.1";

my $MAX_LINE_SIZE = 112;     # For terminal with 115 carateres per line

# Escape sequences for Set Graphics Rendition
my $nocolor   = "\e[0m";
my $brown     = "\e[0;33m";
my $turquoise = "\e[0;36m";
my $grey      = "\e[1;30m";
my $red       = "\e[1;31m";
my $green     = "\e[1;32m";
my $yellow    = "\e[1;33m";
my $blue      = "\e[1;34m";
my $magenta   = "\e[1;35m";
my $cyan      = "\e[1;36m";
my $white     = "\e[1;37m";

my $comment_color = "\e[0;44m";
my $debug_color   = "\e[7;37m";

my $oops="OOPS!";
my $red_oops="\e[1;31m".$oops." ";

# Specific patterns to find the MW version
my $patMWVersion="(MW Version: .*)";

# Specific patterns to find the FW download
my $patFWDownload="Start FW download";
my $patHIFImage="HIF Image (.*)";

# Specific pattern to find extra keywords
my $patKeywords="";

# To store the current line to parse
my $line = "";

# To parse again the current line
my $parse_again = "";

# To store segment when PBF = 1
my $seg_mt_gid_oid = "";
my $seg_payload = "";

# Indicators of the message direction
my $dh2uwbd   = " --> ";
my $uwbd2dh   = "     ";

# Indent of decoded lines 
my $tab_short = "     ";               # Without timestamp
my $tab_long  = "                 ";   # With timestamp hh:mm:ss.ddd

# Variables for display of the message decoding
my $color;                   # Color of the messages
my $device_msg;              # Device of the message
my $time;                    # Timestamp
my $indent;                  # Indent of decoding; according presence or not of timestamp
my $sens;                    # Indication of the message direction
my $bytes;                   # Number of bytes in the frame
my $frame;                   # UCI frame (hexadecimal string)
my $msg;                     # UCI command; response or notification name
my $decode;                  # Detail of decoded UCI message
my $csv_rangedata;           # Range data separated with ;
my $csv_ranging_type;        # Ranging type to add appropriate header in CSV file
my $csv_rframe;              # RFRAME data separated with ;
my $csv_rframe_first;        # RFRAME first data to add appropriate header in CSV file

# File headers
my $fh_input = *STDIN;       # Read input text (STDIN by default)
my $fh_logcat;               # Store all incoming lines
my $fh_decode;               # Store decoded messages without Escape sequences
my $fh_rangedata;            # Store data of ranging session in csv (; as separator)
my $fh_rframe;               # Store data of RFRAME notification in csv (; as separator)
my $fh_dbg;                  # Store DBG messages without Escape sequences

# Store parsed frame to avoid repetition
my $isNoRepeat = 0;
my $frame_memo = "";

# Store ranging type to add appropriate header in Range data CSV file
my $csv_type_memo = "";

# Store FW download mode to avoid wrong parsing
my $isFwDownload = 0;

# To manage frame splitted on multiple lines
my %multi_line = (
"mode"   => "",              # Empty when not in block concatenation
"time"   => "",              # Storage of timestamp during block concatenation
"indent" => "",              # Indent of indent during block concatenation
"sens"   => "",              # Storage of direction frame during block concatenation
"buffer" => "",              # Storage of partial frame during block concatenation
);

# Statistics
my $disp_stat = 1;           # True to display statistics
my @oops_stats = ();         # List of oops

# Input duplication
my $tee = 0;                 # True to duplicate input to STDOUT
                             # Add lines <viki_start> and <wiki_end> to encapsulate decoding

# To manage debug traces
my $disp_debug = 0;          # True to display debug traces on terminal

# To manage UCI Generic Version
my $UciGenericVersion_Major = 0x01;
my $UciGenericVersion_Minor = 0x00;


#########################################################################################
# Hash tables
#########################################################################################
# UCI MT GID OID
### RSP with Status only
my %uci = (
# UCI Core Group
"2000" => "CORE_DEVICE_RESET_CMD",
###"4000" => "CORE_DEVICE_RESET_RSP",
"6001" => "CORE_DEVICE_STATUS_NTF",
"2002" => "CORE_GET_DEVICE_INFO_CMD",
"4002" => "CORE_GET_DEVICE_INFO_RSP",
"2003" => "CORE_GET_CAPS_INFO_CMD",
"4003" => "CORE_GET_CAPS_INFO_RSP",
"2004" => "CORE_SET_CONFIG_CMD",
"4004" => "CORE_SET_CONFIG_RSP",
"2005" => "CORE_GET_CONFIG_CMD",
"4005" => "CORE_GET_CONFIG_RSP",
"6007" => "CORE_GENERIC_ERROR_NTF",

# UWB Session Config Group
"2100" => "SESSION_INIT_CMD",
###"4100" => "SESSION_INIT_RSP",
"2101" => "SESSION_DEINIT_CMD",
###"4101" => "SESSION_DEINIT_RSP",
"6102" => "SESSION_STATUS_NTF",
"2103" => "SESSION_SET_APP_CONFIG_CMD",
"4103" => "SESSION_SET_APP_CONFIG_RSP",
"2104" => "SESSION_GET_APP_CONFIG_CMD",
"4104" => "SESSION_GET_APP_CONFIG_RSP",
"2105" => "SESSION_GET_COUNT_CMD",
"4105" => "SESSION_GET_COUNT_RSP",
"2106" => "SESSION_GET_STATE_CMD",
"4106" => "SESSION_GET_STATE_RSP",
"2107" => "SESSION_UPDATE_CONTROLLER_MULTICAST_LIST_CMD",
###"4107" => "SESSION_UPDATE_CONTROLLER_MULTICAST_LIST_RSP",
"6107" => "SESSION_UPDATE_CONTROLLER_MULTICAST_LIST_NTF",
"2108" => "SESSION_UPDATE_ACTIVE_ROUNDS_ANCHOR_CMD",
"4108" => "SESSION_UPDATE_ACTIVE_ROUNDS_ANCHOR_RSP",
"2109" => "SESSION_UPDATE_ACTIVE_ROUNDS_RECEIVER_CMD",
"4109" => "SESSION_UPDATE_ACTIVE_ROUNDS_RECEIVER_RSP",

# UWB Ranging Session Control Group
"2200" => "RANGE_START_CMD",
###"4200" => "RANGE_START_RSP",
"6200" => "RANGE_DATA_NTF",
"2201" => "RANGE_STOP_CMD",
###"4201" => "RANGE_STOP_RSP",
"2203" => "RANGE_GET_RANGING_COUNT_CMD",
"4203" => "RANGE_GET_RANGING_COUNT_RSP",
"2204" => "BLINK_DATA_TX_CMD",
###"4204" => "BLINK_DATA_TX_RSP",
"6204" => "BLINK_DATA_TX_NTF",
"6220" => "RANGE_CCC_DATA_NTF",
"2221" => "RANGE_RESUME_CMD",
###"4221" => "RANGE_RESUME_RSP",

# Test Group
"2D00" => "TEST_CONFIG_SET_CMD",
"4D00" => "TEST_CONFIG_SET_RSP",
"2D01" => "TEST_CONFIG_GET_CMD",
"4D01" => "TEST_CONFIG_GET_RSP",
"2D02" => "TEST_PERIODIC_TX_CMD",
###"4D02" => "TEST_PERIODIC_TX_RSP",
"6D02" => "TEST_PERIODIC_TX_NTF",
"2D03" => "TEST_PER_RX_CMD",
###"4D03" => "TEST_PER_RX_RSP",
"6D03" => "TEST_PER_RX_NTF",
"2D05" => "TEST_RX_CMD",
###"4D05" => "TEST_RX_RSP",
"6D05" => "TEST_RX_NTF",
"2D06" => "TEST_LOOPBACK_CMD",
###"4D06" => "TEST_LOOPBACK_RSP",
"6D06" => "TEST_LOOPBACK_NTF",
"2D07" => "TEST_STOP_SESSION_CMD",
###"4D07 => "TEST_STOP_SESSION_RSP",
"2D08" => "TEST_SS_TWR_CMD",
###"2D08" => "TEST_SS_TWR_RSP",
"2D08" => "TEST_SS_TWR_NTF",

# Proprietary Group
"6900" => "DATA_CREDIT_NTF",
"6901" => "DATA_TRANSMISSION_STATUS_NTF",
"6902" => "RADAR_RX_NTF",

# Proprietary Group
"2E00" => "CORE_DEVICE_INIT_CMD",
###"4E00" => "CORE_DEVICE_INIT_RSP",
"2E01" => "SE_DO_BIND_CMD",
###"4E01" => "SE_DO_BIND_RSP",
"6E01" => "SE_DO_BIND_NTF",
"6E02" => "DBG_DATA_LOGGER_NTF",
"6E03" => "DBG_BIN_LOG_NTF",
"6E04" => "DBG_CIR0_LOG_NTF",
"6E05" => "DBG_CIR1_LOG_NTF",
"2E06" => "DBG_GET_ERROR_LOG_CMD",
"4E06" => "DBG_GET_ERROR_LOG_RSP",
"2E07" => "DBG_REG_READ_CMD",
"4E07" => "DBG_REG_READ_RSP",
"2E08" => "DBG_REG_WRITE_CMD",
"4E08" => "DBG_REG_WRITE_RSP",
"6E09" => "DBG_PSDU_LOG_NTF",
"2E0A" => "SE_GET_BINDING_COUNT_CMD",
"4E0A" => "SE_GET_BINDING_COUNT_RSP",
"6E0B" => "DBG_RFRAME_LOG_NTF",
"2E0C" => "SE_GET_BINDING_STATUS_CMD",
"4E0C" => "SE_GET_BINDING_STATUS_RSP",
"6E0C" => "SE_GET_BINDING_STATUS_NTF",
"2E0D" => "SE_DO_TEST_LOOP_CMD",
"4E0D" => "SE_DO_TEST_LOOP_RSP",
"6E0D" => "SE_DO_TEST_LOOP_NTF",
"2E0E" => "SE_DO_TEST_CONNECTIVITY_CMD",
###"4E0E" => "SE_DO_TEST_CONNECTIVITY_RSP",
"6E0E" => "SE_DO_TEST_CONNECTIVITY_NTF",
"2E0F" => "GET_ALL_UWB_SESSIONS_CMD",
"4E0F" => "GET_ALL_UWB_SESSIONS_RSP",
"6E10" => "SE_COMM_ERROR_NTF",
"2E11" => "SET_CALIBRATION_CMD",
###"4E11" => "SET_CALIBRATION_RSP",
"2E12" => "GET_CALIBRATION_CMD",
"4E12" => "GET_CALIBRATION_RSP",
"6E13" => "BINDING_STATUS_NTF",
"6E14" => "SCHEDULER_STATUS_NTF",
"6E15" => "UWB_SESSION_KDF_NTF",
"6E16" => "UWB_WIFI_COEX_IND_NTF",
"6E17" => "WLAN_UWB_IND_ERR_NTF",
"2E18" => "DO_CALIBRATION_CMD",
###"4E18" => "DO_CALIBRATION_RSP",
"6E18" => "DO_CALIBRATION_NTF",
"2E19" => "QUERY_TEMPERATURE_CMD",
"4E19" => "QUERY_TEMPERATURE_RSP",
"6E1A" => "SE_COMM_DATA_NTF",
"2E1B" => "UWB_WLAN_UART_CONNECTIVITY_TEST_CMD",
###"4E1B" => "UWB_WLAN_UART_CONNECTIVITY_TEST_RSP",
"6E1B" => "UWB_WLAN_UART_CONNECTIVITY_TEST_NTF",
"2E1C" => "GENERATE_TAG_CMD",
###"4E1C" => "GENERATE_TAG_RSP",
"6E1C" => "GENERATE_TAG_NTF",
"2E1D" => "VERIFY_CALIB_DATA_CMD",
###"4E1D" => "VERIFY_CALIB_DATA_RSP",
"6E1D" => "VERIFY_CALIB_DATA_NTF",
"2E1E" => "CONFIGURE_AUTH_TAG_OPTIONS_CMD",
###"4E1E" => "CONFIGURE_AUTH_TAG_OPTIONS_RSP",
"6E1E" => "CONFIGURE_AUTH_TAG_OPTIONS_NTF",
"2E1F" => "CONFIGURE_AUTH_TAG_VERSION_CMD",
###"4E1F" => "CONFIGURE_AUTH_TAG_VERSION_RSP",
"2E20" => "CALIBRATION_INTEGRITY_PROCTECTION_CMD",
###"4E20" => "CALIBRATION_INTEGRITY_PROCTECTION_RSP",
"2E21" => "GET_INTERFACE_STATUS_CMD",
"4E21" => "GET_INTERFACE_STATUS_RSP",
"6E22" => "UWB_WLAN_COEX_MAX_ACTIVE_GRANT_DURATION_EXCEEDED_WAR_NTF",
"2E23" => "QUERY_UWB_TIMESTAMP_CMD",
"4E23" => "QUERY_UWB_TIMESTAMP_RSP",
"2E24" => "URSK_DELETION_REQ_CMD",
###"4E24" => "URSK_DELETION_REQ_RSP",
"6E24" => "URSK_DELETION_REQ_NTF",
"6E25" => "UWB_WLAN_COEX_DATA_NTF",
"6E26" => "UWB_WLAN_COEX_EXCEPTION_NTF",
);

# Status codes
my %status_code = (
# Generic Status Codes
"00" => "Ok",
"01" => "Rejected",
"02" => "Failed",
"03" => "Syntax error",
"04" => "Invalid param",
"05" => "Invalid range",
"06" => "Invalid message size",
"07" => "Unknown group id",
"08" => "Unknown opcode id",
"09" => "Read only",
"0A" => "Command retry",
# UWB Session Specific Status Codes
"11" => "Session not exist",
"12" => "Session duplicated",
"13" => "Session active",
"14" => "Max sessions exceeded",
"15" => "Session not configured",
"16" => "Active sessions ongoing",
"17" => "Multicast list full",
"18" => "Address not found",
"19" => "Address already present",
# UWB Ranging Session Specific Status Codes
"20" => "Ranging tx failed",
"21" => "Ranging rx timeout",
"22" => "Ranging rx phy dec failed",
"23" => "Ranging rx phy toa failed",
"24" => "Ranging rx phy sts failed",
"25" => "Ranging rx mac dec failed",
"26" => "Ranging rx mac ie dec failed",
"27" => "Ranging rx mac ie missing",
"28" => "Round index not activated",
"29" => "Number of active ranging round exceeded",
"30" => "DL TDoA device address not matching in reply time list",
# Proprietary Status Codes
"50" => "Binding success",
"51" => "Binding failure",
"52" => "Binding limit reached",
"53" => "Calibration in progress",
"54" => "Device temp reached thermal runway",
"55" => "Feature not supported",
"56" => "NUM_PACKET excceds 1000 for TEST_PER_RX",
"57" => "Calibration not configured",
# SE Status Codes
"70" => "No SE",
"72" => "SE recovery failure",
"73" => "SE recovery success",
"74" => "SE APDU Command fail",
# Ranging PHY RX Codes
"81" => "Ranging PHY RX SECDEC decoder failed",
"82" => "Ranging PHY RX RS decoder failed",
"83" => "Ranging PHY RX decode chain failed",
"84" => "Ranging PHY RX data buffer overflow",
"85" => "Ranging PHY RX PHR decoder failed",
"86" => "Ranging PHY RX SYNC or SFD timeout",
"87" => "Ranging PHY RX PHR data rare error",
"88" => "Ranging PHY RX PHR ranging error",
"89" => "Ranging PHY RX PHR preamble duration error",
"8A" => "Max active grant duration exceeded warning",
"8B" => "Ranging suspended",
# Data Transfer Codes
"90" => "Data Transfer error",
"91" => "Data No credit available",
# Coex WLAN UART
"A0" => "Coex WLAN UART response timeout",
"A1" => "Coex WLAN UART response invalid",
);

# CCC Ranging Status
my %ccc_ranging_status = (
"0" => "Success",
"1" => "Timestamp overflow",
"2" => "Transaction took too long and expired",
"7" => "Frame too long",
"8" => "Unavailable key",
"9" => "Secure ranging mode not supported",
"D" => "Ranging mode not supported",
"F" => "Ranging Control Message Lost",
);

# Device Configuration parameters
my %devparam = (
# Device Information Configurations
"00" => "DEVICE_STATE",
"01" => "LOW_POWER_MODE",
);

# Device Information Proprietary E3 parameters
my %devparam_E3 = (
"00" => "DEVICE_NAME",
"01" => "FIRMWARE_VERSION",
"02" => "PLL_VCO_CODE",
"03" => "NXP_UCI_VERSION",
"04" => "FW_BOOT_MODE",
);

# Device Capability parameters
my %capaparam = (
"00" => "FIRA_PHY_VERSION_RANGE",
"01" => "FIRA_MAC_VERSION_RANGE",
"02" => "DEVICE_ROLES",
"03" => "RANGING_METHOD",
"04" => "STS_CONFIG",
"05" => "MULTI_NODE_MODE",
"06" => "RANGING_TIME_STRUCT",
"07" => "SCHEDULED_MODE",
"08" => "HOPPING_MODE",
"09" => "BLOCK_STRIDING",
"0A" => "UWB_INITIATION_TIME",
"0B" => "CHANNELS",
"0C" => "RFRAME_CONFIG",
"0D" => "CC_CONSTRAINT_LENGTH",
"0E" => "BPRF_PARAMETER_SETS",
"0F" => "HPRF_PARAMETER_SETS",
"10" => "AOA_SUPPORT",
"11" => "EXTENDED_MAC_ADDRESS",
"A0" => "SLOT_BITMASK",
"A1" => "SYNC_CODE_INDEX_BITMASK",
"A2" => "HOPPING_CONFIG_BITMASK",
"A3" => "CHANNEL_BITMASK",
"A4" => "SUPPORTED_PROTOCOL_VERSION",
"A5" => "SUPPORTED_UWB_CONFIG_ID",
"A6" => "SUPPORTED_PULSESHAPE_COMBO",
);

# Device Capability Proprietary E0 parameters
my %capaparam_E0 = (
"00" => "UWBS_MAX_UCI_PAYLOAD_LENGTH",
"01" => "UWBS_INBAND_DATA_BUFFER_BLOCK_SIZE",
"02" => "UWBS_INBAND_DATA_MAX_BLOCKS",
);

# Device Configuration Proprietary E4 parameters
my %devparam_E4 = (
"00" => "DELAY_CALIBRATION_VALUE",
"01" => "AOA_CALIBRATION_CTRL",
"02" => "DPD_WAKEUP_SRC",
"03" => "WTX_COUNT_CONFIG",
"04" => "DPD_ENTRY_TIMEOUT",
"05" => "WIFI_COEX_FEATURE",
"26" => "TX_BASE_BAND_CONFIG",
"27" => "DDFS_TONE_CONFIG",
"28" => "TX_PULSE_SHAPE_CONFIG",
"30" => "CLK_CONFIG_CTRL",
"31" => "HOST_MAX_UCI_PAYLOAD_LENGTH",
"32" => "UWB_WLAN_5GH_CHANNEL_INTERFERENCE_LIST",
"33" => "NXP_EXTENDED_NTF_CONFIG",
"34" => "CLOCK_PRESENT_WAITING_TIME",
"35" => "INITIAL_RX_ON_OFFSET_ABS",
"36" => "INITIAL_RX_ON_OFFSET_REL",
"40" => "AOA_CALIB_CTRL_RX_ANT_PAIR_1_CH5",
"41" => "AOA_CALIB_CTRL_RX_ANT_PAIR_1_CH9",
"42" => "AOA_CALIB_CTRL_RX_ANT_PAIR_2_CH5",
"43" => "AOA_CALIB_CTRL_RX_ANT_PAIR_2_CH9",
"44" => "AOA_CALIB_CTRL_AVG_PDOA",
"45" => "AOA_CALIB_CTRL_THRESHOLD_PDOA",
);

# Device Configuration Proprietary E5 parameters
my %devparam_E5 = (
"00" => "DUMP_SE_COMM_DATA",
"01" => "COMMAND_TIMESTAMP_NTF",
);

# Application Configuration parameters
my %appparam = (
"00" => "DEVICE_TYPE",
"01" => "RANGING_ROUND_USAGE",
"02" => "STS_CONFIG",
"03" => "MULTI_NODE_MODE",
"04" => "CHANNEL_NUMBER",
"05" => "NUMBER_OF_CONTROLEES",
"06" => "DEVICE_MAC_ADDRESS",
"07" => "DST_MAC_ADDRESS",
"08" => "SLOT_DURATION",
"09" => "RANGING_INTERVAL",
"0A" => "STS_INDEX",
"0B" => "MAC_FCS_TYPE",
"0C" => "RANGING_ROUND_PHASE_CONTROL",
"0D" => "AOA_RESULT_REQ",
"0E" => "RANGE_DATA_NTF_CONFIG",
"0F" => "RANGE_DATA_NTF_PROXIMITY_NEAR",
"10" => "RANGE_DATA_NTF_PROXIMITY_FAR",
"11" => "DEVICE_ROLE",
"12" => "RFRAME_CONFIG",
"14" => "PREAMBLE_CODE_INDEX",
"15" => "SFD_ID",
"16" => "PSDU_DATA_RATE",
"17" => "PREAMBLE_DURATION",
"1A" => "RANGING_TIME_STRUCT",
"1B" => "SLOTS_PER_RR",
"1C" => "TX_ADAPTIVE_PAYLOAD_POWER",
"1E" => "RESPONDER_SLOT_INDEX",
"1F" => "PRF_MODE",
"22" => "SCHEDULED_MODE",
"23" => "KEY_ROTATION",
"24" => "KEY_ROTATION_RATE",
"25" => "SESSION_PRIORITY",
"26" => "MAC_ADDRESS_MODE",
"27" => "VENDOR_ID",
"28" => "STATIC_STS_IV",
"29" => "NUMBER_OF_STS_SEGMENTS",
"2A" => "MAX_RR_RETRY",
"2B" => "UWB_INITIATION_TIME",
"2C" => "HOPPING_MODE",
"2D" => "BLOCK_STRIDE_LENGTH",
"2E" => "RESULT_REPORT_CONFIG",
"2F" => "IN_BAND_TERMINATION_ATTEMPT_COUNT",
"30" => "SUB_SESSION_ID",
"31" => "BPRF_PHR_DATA_RATE",
"32" => "MAX_NUMBER_OF_MEASUREMENTS",
"33" => "BLINK_RANDOM_INTERVAL",
"34" => "TDOA_REPORT_FREQUENCY",
"35" => "STS_LENGTH",
"38" => "DL_TDOA_TIME_REFERENCE_ANCHOR",
"A0" => "HOP_MODE_KEY",
"A1" => "MAX_BLOCK_NUM",
"A3" => "RANGING_PROTOCOL_VER",
"A4" => "UWB_CONFIG_ID",
"A5" => "PULSESHAPE_COMBO",
"A6" => "URSK_TTL",
);

# Application Configuration Proprietary E3 parameters
my %appparam_E3 = (
"00" => "TOA_MODE",
"01" => "CIR_CAPTURE_MODE",
"02" => "MAC_PAYLOAD_ENCRYPTION",
"03" => "RX_ANTENNA_POLARIZATION_OPTION",
"05" => "SESSION_SYNC_ATTEMPTS",
"06" => "SESSION_SHED_ATTEMPTS",
"07" => "SCHED_STATUS_NTF",
"08" => "TX_POWER_DELTA_FCC",
"09" => "TEST_KDF_FEATURE",
"0A" => "DUAL_AOA_PREAMBLE_STS",
"0B" => "TX_POWER_TEMP_COMPENSATION",
"0C" => "WIFI_COEX_MAX_TOLERANCE_COUNT",
"0D" => "ADAPTIVE_HOPPING_THRESHOLD",
"0E" => "RX_MODE",
"0F" => "RX_ANTENNA_SELECTION",
"10" => "TX_ANTENNA_SELECTION",
"11" => "MAX_CONTENTION_PHASE_LENGTH",
"12" => "CONTENTION_PHASE_UPDATE",
"13" => "AUTHENTICITY_TAG",
"14" => "RX_NBIC_CONFIG",
"15" => "MAC_CFG",
"16" => "SESSION_INBAND_DATA_TX_BLOCKS",
"17" => "SESSION_INBAND_DATA_RX_BLOCKS",
"18" => "SUSPEND_RANGING",
"19" => "RX_ANTENNA_SELECTION_RFM",
"1A" => "DATA_TRANSFER_MODE",
);

# Application Configuration Proprietary E4 parameters
my %appparam_E4 = (
# Debug Configuration
"00" => "THREAD_SECURE",
"01" => "THREAD_SECURE_ISR",
"02" => "THREAD_NON_SECURE_ISR",
"03" => "THREAD_SHELL",
"04" => "THREAD_PHY",
"05" => "THREAD_RANGING",
"06" => "THREAD_SECURE_ELEMENT",
"07" => "THREAD_UWB_WLAN_COEX",
"10" => "DATA_LOGGER_NTF",
"11" => "CIR_LOG_NTF",
"12" => "PSDU_LOG_NTF",
"13" => "RFRAME_LOG_NTF",
"14" => "TEST_CONTENTION_RANGING_FEATURE",
"15" => "CIR_CAPTURE_WINDOW",
"16" => "RANGING_TIMESTAMP_NTF",
);

# Application Configuration Proprietary E5 parameters
my %appparam_E5 = (
# Debug Configuration
"00" => "RADAR_MODE",
"04" => "RADAR_HOPPING_SLOT",
"05" => "RADAR_BULK_TRANSMISSIONS",
"06" => "RADAR_CIR_START_INDEX",
"07" => "RADAR_CIR_NUM_SAMPLES",
"08" => "RADAR_CIR_START_OFFSET",
);

# Test Configuration parameters
my %testparam = (
"00" => "NUM_PACKETS",
"01" => "T_GAP",
"02" => "T_START",
"03" => "T_WIN",
"04" => "RANDOMIZE_PSDU",
"05" => "PHR_RANGING_BIT",
"06" => "RMARKER_TX_START",
"07" => "RMARKER_RX_START",
"08" => "STS_INDEX_AUTO_INCR",
);

# Test Configuration Proprietary E5 parameters
my %testparam_E5 = (
# Test Configuration
"00" => "RSSI_AVG_FILT_CNT",
"01" => "RSSI_CALIBRATION_OPTION",
"02" => "AGC_GAIN_VAL_RX",
"03" => "TEST_SESSION_STS_KEY_OPTION",
);


# Device Reset
my %dev_reset = (
"00" => "UWBD reset",
);

# Device Status
my %dev_status = (
"00" => "STATUS_INIT",
"01" => "STATUS_READY",
"02" => "STATUS_ACTIVE",
"FF" => $red_oops."STATUS_ERROR",
);

# FW Boot mode
my %fw_boot_mode= (
"00" => "Factory mode",
"01" => "User mode",
);

# Session Types
my %session_type = (
"00" => "Ranging session",
"B0" => "Data Transfer session",
"D0" => "Device test mode",
"F0" => "Radar",
);

# Session State
my %session_state = (
"00" => "Session initialized",
"01" => "Session deinitialized",
"02" => "Session active",
"03" => "Session idle",
);

# Session Reason
my %session_reason = (
"00" => "State change with session management commands",
"01" => "Max ranging round retry count reached",
"02" => "Max ranging blocks reached",
"20" => "Error slot length not supported",
"21" => "Error insufficient slots per RR",
"22" => "Error MAC address mode not supported",
"23" => "Error invalid ranging interval",
"24" => "Error invalid STS configuration",
"25" => "Error invalid RFrame configuration",
"26" => "Error PRF Mode BPRF invalid PREAMBLE_CODE_INDEX",
"27" => "Error PRF Mode BPRF invalid SFD_ID",
"28" => "Error PRF Mode BPRF invalid PSDU_DATA_RATE",
"29" => "Error PRF Mode BPRF invalid PREAMBLE_DURATION",
"2A" => "Error PRF Mode HPRF invalid PREAMBLE_CODE_INDEX",
"2B" => "Error PRF Mode HPRF invalid PSDU_DATA_RATE",
"2C" => "Error PRF Mode HPRF invalid SFD_ID",
"2D" => "Error PSDU_DATA_RATE invalid STS_LENGTH",
"2E" => "Error PSDU_DATA_RATE invalid PREAMBLE_DURATION",
"2F" => "Error PSDU_DATA_RATE invalid RFRAME_CONFIG",
"30" => "Error ERR_RX_MODE invalid RX_ANT_PAIR_SELECTION",
"31" => "Error ERR_NUM_OF_STS_SEGMENTS invalid RFRAME_CONFIG",
"32" => "Error DUAL_AOA_PREAMBLE_STS invalid RX_MODE",
"33" => "Error DUAL_AOA_PREAMBLE_STS invalid RFRAME_CONFIG",
"34" => "Error STS_LEN invalid SLOT_DURATION",
"35" => "Error RANGING_METHOD invalid MAC_CFG",
"36" => "Error invalid NUMBER_OF_CONTROLEES",
"37" => "Error Time scheduled Ranging Max Ranging reply time exceeded",
"38" => "Error Time scheduled Ranging invalid Destination Address List",
"39" => "Error Time scheduled Ranging invalid SUB_SESSION_ID in PHY Access usecase",
"3A" => "Error Time scheduled Ranging invalid Result Report Config",
"3B" => "Error Time scheduled Ranging invalid Ranging Round Control Config",
"3C" => "Error Time scheduled Ranging invalid Max TDoA Session Count Reached",
"3D" => "Error Contention based Ranging invalid Ranging Round Control Config",
"3E" => "Error Contention based Ranging invalid RANGING_METHOD",
"3F" => "Error Contention based Ranging invalid PPDU_CONFIG",
"40" => "Error Contention based Ranging invalid STS_CONFIG",
"41" => "Error Contention based Ranging invalid HOPPING_MODE",
"42" => "Error Contention based Ranging invalid Max Ranging reply time exceeded",
"43" => "Error AOA not supported in Single RX",
"44" => "Error One Way Ranging invalid BLINK_RANDOM_INTERVAL",
"45" => "Error STS Config PHY Access invalid MAC_ADDRESS_MODE",
"46" => "Error STS Config PHY Access invalid MULTI_NODE_MODE",
"47" => "Error PRF Moce BPRF invalid STS_LENGTH",
"48" => "Error Duplicate Destination Address detected",
"49" => "Error Time scheduled Ranging invalid ADAPTIVE_HOPPING_THRESHOLD",
"4A" => "Error One Way Ranging unsupported Ranging Limit",
"4B" => "Error Key Rotation invalid STS_CONFIG",
"4C" => "Error Session Type invalid HOPPING_MODE",
"80" => "Error no ranging data in SE",
"81" => "Error Dynamic STS key fetch failure",
"82" => "Error Dynamic STS not supported",
"83" => "Session stopped due to In Band stop signal",
"84" => "Feature not supported for Model ID",
"85" => "Error RX_MODE TOA_MODE mismatch",
"86" => "Error STS Config PHY Access Test KDF unsupported",
"87" => "Error Insufficient memory for Inband data",
);

# Param ID Status
my %id_status = (
"04" => "Invalid param",
"05" => "Invalid range",
"13" => "Session active",
);

# Session Update Action
my %update_action = (
"00" => "Add controlee short address",
"01" => "Delete controlee short address",
);

# Session Update Status
my %update_status = (
"00" => "Multicast list update",
"01" => $red_oops."Error multicast list full",
"02" => $red_oops."Error key fetch fail",
"03" => $red_oops."Error sub-session ID not found",
);

# Device Role
my %device_role = (
"00" => "Responder",
"01" => "Initiator",
"02" => "Master Anchor",
"03" => "Initiator & Responder",
"04" => "Receiver",
);

# RCR Indications
my %rcr_indication = (
"00" => "No RCR is sent/received",
"01" => "RCR is sent/received in current ranging round",
);

# Ranging Measurement Type
my %ranging_measurement_type = (
"00" => "One Way Ranging Measurement (TDoA)",
"01" => "Two Way Ranging Measurement (SS-TWR, DS-TWR)",
"02" => "Downlink TDoA Measurement",
);

# Wifi-CoEx Status Code
my %wifi_coex_status_code = (
"00" => "Medium Grant Request rejected",
"01" => "Medium Grant Request accepted",
"02" => "Medium Grant Request timeout",
"03" => "BREAK Condition is set",
"04" => "BREAK Condition is released",
"05" => "NBIC is enabled",
"06" => "NBIC is disabled",
);

# Frame Type
my %frame_type = (
"00" => "BLINK",
"01" => "SYNC",
);

# Message Type
my %message_type = (
"00" => "RIM",
"01" => "RRM",
"02" => "RFM",
);

# Line of Sight Type
my %los_type = (
"00" => "LoS",
"01" => "NLos",
"FF" => "Undet",
);

# Radar Data Type
my %radar_data_type = (
"00" => "CIR samples",
);

# Variant parameters
my %variant = (
"0000" => "Default value",
"0101" => "Board variant NXPREF v1",
"0102" => "Board variant NXPREF v2",
"2A03" => "Board variant Custom v3",
"7301" => "Board variant Rhodes v1",
"7302" => "Board variant Rhodes v2",
"7304" => "Board variant Rhodes v4",
);

# Binding State
my %binding_state = (
"00" => "No bound",
"01" => "Bound, unlocked",
"02" => "Bound, locked",
"03" => "Unknown",
"04" => "No SE",
);

# Exception Type
my %exception_type = (
"01" => "Hard Fault",
"02" => "Bus Fault",
"04" => "Secure Fault",
"08" => "Usage Fault",
"10" => "Watchdog",
"20" => "CoolFlux Fault",
"40" => "Assert Fault log",
);

# RF RX Test
my %rf_rx_test = (
"01" => "Hard Fault",
"02" => "Bus Fault",
"04" => "Secure Fault",
"08" => "Usage Fault",
"10" => "Watchdog",
"20" => "CoolFlux Fault",
"40" => "Assert Fault log",
);

# RFrame Dec Status
my %rframe_dec_status = (
"00" => "Signal acquisition failed",
"01" => "Single Error Correction decoding failed",
"02" => "Reed Solomon decoding failed",
"03" => "Generic error for packet decode failure",
"04" => "Packet decode success",
"05" => "No data frame received",
"06" => "Generic receive error",
"07" => "Generir error for STS mismatch failure",
"08" => "ToA detect failure",
"09" => "PHR decoding failure",
"0A" => "Sync or start frame delimiter is not received",
"0B" => "PHR data rate error",
"0C" => "PHR ranging error",
"0D" => "RX PUR preamble duration error"
);

# Binding available
my %binding_available = (
"00" => "Valid binding not available",
"01" => "Valid binding is available",
);

# Binding Status
my %binding_status = (
"00" => "Success",
"01" => "Fail",
);

# SE Test Loop Status
my %se_test_loop_status = (
"00" => "Success",
"01" => "Test not present",
"FF" => "Error",
);

# SE Test Loop result
my %se_test_loop_result = (
"00" => "Test completed",
"01" => "Test aborted",
);

# SE Test Connectivity
my %se_test_connectivity_status = (
"00" => "Success",
"01" => "SE error",
"02" => "Infinite WTX (> WTX Max count)",
"03" => "I2C Write fail between UWB and eSE",
"04" => "I2C Read fail with IRQ Low (I2C NACK)",
"05" => "I2C Read fail with IRQ High (I2C NACK)",
"06" => "I2C timed out on communication",
"07" => "I2C Write timed out with IRQ High",
);

# Set Calibration parameter
my %set_calibration_param = (
"00" => "VCO_PLL",
"01" => "TX_POWER",
"02" => "38.4MHz_XTAL_CAP_GM_CTRL",
"03" => "RSSI_CALIB_CONSTANT1",
"04" => "RSSI_CALIB_CONSTANT2",
"05" => "SNR_CALIB_CONSTANT",
"06" => "MANUAL_TX_POW_CTRL",
"07" => "PDOA1_OFFSET",
"08" => "PA_PPA_CALIB_CTRL",
"09" => "TX_TEMPERATURE_COMP",
"0A" => "PDOA2_OFFSET",
"0B" => "AOA_MULTIPOINT_CALIB",
);

# Calibration state
my %calibration_state = (
"00" => "Default value",
"01" => "Not integrity protected",
"02" => "Integrity check is pending",
"03" => "Integrity check is verified by Device specific tag",
"04" => "Integrity check is verified by Model specific tag",
);

# Scheduler Status
my %scheduler_status = (
"00" => "Success",
"01" => "Cannot schedule",
"02" => "Sync failure",
"03" => "Wifi coex protocol violation",
);

# KDF parameter
my %kdf_param = (
"00" => "KDF_BLOCK_INDEX",
"01" => "KDF_STS_INDEX",
"02" => "KDF_CONFIG_DIGEST",
"03" => "KDF_DERIVED_AUTH_IV",
"04" => "KDF_DERIVED_AUTH_KEY",
"05" => "KDF_DERIVED_PAYLOAD_KEY",
"06" => "KDF_SALTED_HASH",
);

# WIFI Co-existence Status
my %wifi_coex_status = (
"00" => "High to Low",
"01" => "Low to High",
);

# WLAN UWB IND Status
my %wlan_uwb_ind_status = (
"00" => "WLAN UWB IND High at RR start",
"01" => "WLAN UWB IND High during RR",
);

# Do Calibration parameter
my %do_calibration_param = (
"00" => "VCO PLL",
"01" => "PA PPA CALIB CTRL",
);

# Tag option
my %tag_option = (
"00" => "Device specific tag",
"01" => "Model specific tag",
);

# Interface
my %interface = (
"00" => "I2C interface (eSE)",
);

# Interface Status
my %interface_status = (
"00" => "I2C interface is Idle",
"01" => "I2C interface is Busy",
);

# URSK Deletion Status
my %ursk_deletion_status = (
"00" => "RDS removed successfully",
"01" => "RDS not found",
"02" => "Interface error encountered",
);

# Force Error Option
my %force_error_option = (
"00" => "Forbid response for next command",
"01" => "Forbid response infinitely",
"02" => "Force FW assert/crash",
"03" => "Forbid session status notification",
);



#########################################################################################
# Sub functions
#########################################################################################

#
# Print argument on terminal
# And write the argument without Escape sequences
#     in case of option '-decode=[file_name]'
#
sub imprime {
    
    print "<viki_start>\n" if ($tee);
    
    print @_;
    
    print "<viki_end>\n" if ($tee);
    
    if (defined $fh_decode) {
        foreach (@_) {s/\e\[[0-9;]*m//g};
        print $fh_decode @_;
    }
}

#
# Write the DBG messages without Escape sequences
#     in case of option '-dbg=[file_name]'
#
sub dbg_store {
    foreach (@_) {s/\e\[[0-9;]*m//g};
    print $fh_dbg @_;
}

#
# Print debug traces on terminal, with specifc debug color
#
sub debug_print {
    if ($disp_debug) {
        print $debug_color;
        print @_;
        print $nocolor."\n";
    }
}


#
# Decore UCI message
# And fill variables $msg and $decode
#
sub UciParser {
    my $is_truncated = 0;
    
    # Payload length
    my $payload_length = hex(substr($frame,6,2));
    
    # Extended Payload length
    if (hex(substr($frame,2,2)) & 0x80) {
        $payload_length = (256*$payload_length)+hex(substr($frame,4,2));
    }
    
    # Check Payload length
    if ($payload_length != ((length($frame)/2)-4)) {
        $decode .= "   ".$red_oops."Message length error !!!".$nocolor;
        $is_truncated = 1;
    }
    
    my $payload = substr($frame,8);
    
    # Packet Boundary Flag
    my $pbf = hex(substr($frame,0,1)) & 0x01;
    
    # UCI parser according the Message Type, the Group Identifer and the Opcode Identifier
    # Hide Packet Boundary Flag (PBF) and Extended Payload Length flag
    my $mt_gid_oid = sprintf("%0.2X",hex(substr($frame,0,2)) & 0xEF);
    $mt_gid_oid .= sprintf("%0.2X",hex(substr($frame,2,2)) & 0x3F);
    
    # Check message type
    if ($mt_gid_oid !~ /^0|2|4|6/) {
        $decode .= "   ".$red_oops."Unknown Message Type".$nocolor;
        
        # Exit UCI Parser
        return;
    }
    
    # Abnormal status on response
    if ($mt_gid_oid =~ /^4[0-9A-F]{3}/) {
        if (($mt_gid_oid eq "4E06") || ($mt_gid_oid eq "4E07") || ($mt_gid_oid eq "4E21")) {
            # No status byte at first payload byte for
            #    DBG_GET_ERROR_LOG_RSP
            #    DBG_REG_READ_RSP
            #    GET_INTERFACE_STATUS_RSP
            # => individual management
        }
        elsif (($mt_gid_oid eq "4004") || ($mt_gid_oid eq "4103") || ($mt_gid_oid eq "4108") || ($mt_gid_oid eq "4109") || ($mt_gid_oid eq "4D01") || ($mt_gid_oid eq "4E08") || ($mt_gid_oid eq "4E0C") || ($mt_gid_oid eq "4E0D")) {
            # Individual management
            #    CORE_SET_CONFIG_RSP, SESSION_SET_APP_CONFIG_RSP and TEST_CONFIG_SET_RSP for parameter status
            #    SESSION_UPDATE_ACTIVE_ROUNDS_ANCHOR_RSP and SESSION_UPDATE_ACTIVE_ROUNDS_RECEIVER_RSP for index status
            #    DBG_REG_WRITE_RSP for DBG store
            #    SE_GET_BINDING_STATUS_RSP and SE_DO_TEST_LOOP_RSP for specific status
        } else {
            if (substr($payload,0,2) ne "00") {
                # Error status code only
                $decode .= "   ".$red_oops.($status_code{substr($payload,0,2)} || "???").$nocolor;
                
                # Exit UCI Parser
                return;
            }
        }
    }
    
    # Check if the Group Identifer and the Opcode Identifier is in the table
    if (exists($uci{$mt_gid_oid})) {
        # Formating of $msg
        if ($mt_gid_oid =~ /^2/) {
            # UCI command
            $msg = "   -=(".$uci{$mt_gid_oid}.")=-";
        }
        elsif ($mt_gid_oid =~ /^4/) {
            # UCI response
            $msg = "   ";
        }
        elsif ($mt_gid_oid =~ /^6/) {
            # UCI notification
            $msg = "   {{".$uci{$mt_gid_oid}."}}";
        }
        
        if ($pbf == 1) {
            if ($seg_mt_gid_oid ne $mt_gid_oid) {
                $seg_mt_gid_oid = $mt_gid_oid;
                
                # Copy payload in Segment
                $seg_payload = $payload;
            } else {
                # Concatenate payload in Segment
                $seg_payload .= $payload;
            }
            
            $decode .= "   Segment".$nocolor;
                
            # Exit UCI Parser
            return;
        } elsif ($seg_payload ne "") {
            if ($seg_mt_gid_oid eq $mt_gid_oid) {
                # Complete Segment
                $payload = $seg_payload.$payload;
            }
            
            # Clear Segment
            $seg_mt_gid_oid = "";
            $seg_payload = "";
        }
        
        debug_print "\nPayload:".$payload;
        
        # Decoding UCI payload
        if ($mt_gid_oid eq "2000") {
            # CORE_DEVICE_RESET_CMD
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Reset Config
            $decode .= "   ".($dev_reset{substr($payload,$byte_idx,2)} || "???");
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6001") {
            # CORE_DEVICE_STATUS_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Status
            $decode .= "   ".($dev_status{substr($payload,$byte_idx,2)} || "???");
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "4002") {
            # CORE_GET_DEVICE_INFO_RSP
            
            $decode .= "\n".$indent.$brown;
            
            # Put Byte index after Status
            my $byte_idx = 2;
            
            # UCI Generic Version
            $UciGenericVersion_Major = hex(substr($payload,$byte_idx,2));
            $UciGenericVersion_Minor = hex(substr($payload,$byte_idx+2,2));
            $byte_idx += 4;
                        
            $decode .= " UCI Generic ".$UciGenericVersion_Major.".".$UciGenericVersion_Minor;
            
            # MAC Version
            my $MacVersion_Major = hex(substr($payload,$byte_idx,2));
            my $MacVersion_Minor = hex(substr($payload,$byte_idx+2,2));
            $byte_idx += 4;
            
            $decode .= "   MAC ".$MacVersion_Major.".".$MacVersion_Minor;
            
            # PHY Version
            my $PhyVersion_Major = hex(substr($payload,$byte_idx,2));
            my $PhyVersion_Minor = hex(substr($payload,$byte_idx+2,2));
            $byte_idx += 4;
            
            $decode .= "   PHY ".$PhyVersion_Major.".".$PhyVersion_Minor;
            
            # UCI Test Version
            my $UciTestVersion_Major = hex(substr($payload,$byte_idx,2));
            my $UciTestVersion_Minor = hex(substr($payload,$byte_idx+2,2));
            $byte_idx += 4;
            
            $decode .= "   UCI Test ".$UciTestVersion_Major.".".$UciTestVersion_Minor;
            
            # Manufacturer Specific Information
            my $manufacturer_info_length = hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            if ($manufacturer_info_length > 0) {
                while ($byte_idx < (($manufacturer_info_length+10)*2)) {
                    my $param_id = substr($payload,$byte_idx,4);
                    $byte_idx += 4;
                    
                    my $param_length = hex(substr($payload,$byte_idx,2));
                    $byte_idx += 2;
                    
                    if ($param_id eq "E300") {
                        # Device name
                        $decode .= "\n".$indent.$brown."   Device:";
                        
                        foreach (1..$param_length) {
                            my $char = hex(substr($payload,$byte_idx,2));
                            $byte_idx += 2;
                            
                            # Display only printable characters (0x20 - 0x7E)
                            if (($char >= 0x20) && ($char <= 0x7E)) {
                                $decode .= chr($char);
                            }
                        }
                    } elsif ($param_id eq "E301") {
                        # Firmware version
                        $decode .= "\n".$indent.$brown;
                        
                        my $fw_version = substr($payload,$byte_idx,$param_length*2);
                        $byte_idx += $param_length*2;
                        
                        $decode .= "   FW:".substr($fw_version,0,2).".".substr($fw_version,2,2);
                        $decode .= " (RC ".substr($fw_version,4,2).")";
                    } elsif ($param_id eq "E302") {
                        # NXP UCI version
                        $decode .= "\n".$indent.$brown;
                        
                        my $nxp_uci_version = substr($payload,$byte_idx,$param_length*2);
                        $byte_idx += $param_length*2;
                        
                        $decode .= "   NXP UCI:".substr($nxp_uci_version,0,2).".".substr($nxp_uci_version,2,2);
                        $decode .= " (Patch ".substr($nxp_uci_version,4,2).")";
                    } elsif ($param_id eq "E303") {
                        # NXP Chip ID
                        $decode .= "\n".$indent.$brown;
                        
                        my $nxp_chip_id = substr($payload,$byte_idx,$param_length*2);
                        $byte_idx += $param_length*2;
                        
                        $decode .= "   NXP Chip ID:".$nxp_chip_id;
                    } elsif ($param_id eq "E304") {
                        # FW Boot mode
                        $decode .= "\n".$indent.$brown;
                        
                        my $nxp_fw_boot = substr($payload,$byte_idx,$param_length*2);
                        $byte_idx += $param_length*2;
                        
                        $decode .= "   FW Boot:".($fw_boot_mode{$nxp_fw_boot} || "???");
                    } elsif ($param_id eq "E305") {
                        # NXP FIRA UCI Generic version
                        $decode .= "\n".$indent.$brown;
                        
                        my $nxp_fira_uci_generic_version = substr($payload,$byte_idx,$param_length*2);
                        $byte_idx += $param_length*2;
                        
                        $decode .= "   NXP FIRA UCI Generic:".substr($nxp_fira_uci_generic_version,0,2);
                        $decode .= ".".substr($nxp_fira_uci_generic_version,2,2);
                        $decode .= " (Patch ".substr($nxp_fira_uci_generic_version,4,2).")";
                    } elsif ($param_id eq "E306") {
                        # NXP FIRA UCI Test version
                        $decode .= "\n".$indent.$brown;
                        
                        my $nxp_fira_uci_test_version = substr($payload,$byte_idx,$param_length*2);
                        $byte_idx += $param_length*2;
                        
                        $decode .= "   NXP FIRA UCI Test:".substr($nxp_fira_uci_test_version,0,2);
                        $decode .= ".".substr($nxp_fira_uci_test_version,2,2);
                        $decode .= " (Patch ".substr($nxp_fira_uci_test_version,4,2).")";
                    } elsif ($param_id eq "E307") {
                        # UWBS Max PPM value
                        $decode .= "\n".$indent.$brown;
                        
                        my $uwbs_max_ppm_value = substr($payload,$byte_idx,$param_length*2);
                        $byte_idx += $param_length*2;
                        
                        $decode .= "   UWBS Max PPM value:".$uwbs_max_ppm_value;
                    } else {
                        $decode .= "\n".$indent.$brown;
                        
                        my $value = substr($payload,$byte_idx,$param_length*2);
                        $byte_idx += $param_length*2;
                        
                        $decode .= "   [".$param_id."]:".$value;
                    }
                }
           }
           
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "4003") {
            # CORE_GET_CAPS_INFO_RSP
            
            # Put Byte index after Status
            my $byte_idx = 2;
            
            $decode .= "\n".$indent.$brown;
            my $line_length = length($indent);
            
            # Number of Capability parameters
            my $nb_params = hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            foreach (1..$nb_params) {
                my $param_id = substr($payload,$byte_idx,2);
                $byte_idx += 2;
                
                if ($param_id eq "E0") {
                    # Device Capability Extended E0 parameter
                    $param_id = substr($payload,$byte_idx,2);
                    $param_id = $capaparam_E0{$param_id} || "?E0".$param_id."?";
                    $byte_idx += 2;
                } else {
                    # UCI Capability parameter
                    $param_id = $capaparam{$param_id} || "?".$param_id."?";
                }
                
                my $param_length = hex(substr($payload,$byte_idx,2));
                $byte_idx += 2;
                
                # Calculate length for indent, space, param id and colon
                my $busy_space = length($indent)+length($param_id)+2;
                
                # Truncate the value if exceeds the size of terminal width
                my $value = (($param_length*2) > ($MAX_LINE_SIZE-$busy_space)) ? substr($payload,$byte_idx,$MAX_LINE_SIZE-$busy_space-3)."..." : substr($payload,$byte_idx,$param_length*2);
                $byte_idx += $param_length*2;
                
                # Check if decoding exceeds the size of terminal width
                $line_length += length($param_id)+length($value)+4;
                
                if ($line_length > $MAX_LINE_SIZE) {
                    # Add new line
                    $decode .= "\n".$indent;
                    $line_length = length($indent)+length($param_id)+length($value)+2;
                }
                
                $decode .= " ".$param_id.":".$value."  ";
            }
            
            $decode .= $nocolor;
        }
        
        elsif (($mt_gid_oid eq "2004") || ($mt_gid_oid eq "4005")) {
            # CORE_SET_CONFIG_CMD or CORE_GET_CONFIG_RSP
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Skip Status of CORE_GET_CONFIG_RSP
            if ($mt_gid_oid eq "4005") {
                $byte_idx += 2;
            }
            
            $decode .= "\n".$indent.$brown;
            my $line_length = length($indent);
            
            # Number of parameters
            my $nb_params = hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            foreach (1..$nb_params) {
                my $param_id = substr($payload,$byte_idx,2);
                $byte_idx += 2;
                
                if ($param_id eq "E3") {
                    # Device Extended E3 parameter
                    $param_id = substr($payload,$byte_idx,2);
                    $param_id = $devparam_E3{$param_id} || "?E3".$param_id."?";
                    $byte_idx += 2;
                } elsif ($param_id eq "E4") {
                    # Device Extended E4 parameter
                    $param_id = substr($payload,$byte_idx,2);
                    $param_id = $devparam_E4{$param_id} || "?E4".$param_id."?";
                    $byte_idx += 2;
                } elsif ($param_id eq "E5") {
                    # Device Extended E5 parameter
                    $param_id = substr($payload,$byte_idx,2);
                    $param_id = $devparam_E5{$param_id} || "?E4".$param_id."?";
                    $byte_idx += 2;
                } else {
                    # UCI Device parameter
                    $param_id = $devparam{$param_id} || "?".$param_id."?";
                }
                
                my $param_length = hex(substr($payload,$byte_idx,2));
                $byte_idx += 2;
                
                # Calculate length for indent, space, param id and colon
                my $busy_space = length($indent)+length($param_id)+2;
                
                # Truncate the value if exceeds the size of terminal width
                my $value = (($param_length*2) > ($MAX_LINE_SIZE-$busy_space)) ? substr($payload,$byte_idx,$MAX_LINE_SIZE-$busy_space-3)."..." : substr($payload,$byte_idx,$param_length*2);
                $byte_idx += $param_length*2;
                
                # Check if decoding exceeds the size of terminal width
                $line_length += length($param_id)+length($value)+4;
                
                if ($line_length > $MAX_LINE_SIZE) {
                    # Add new line
                    $decode .= "\n".$indent;
                    $line_length = length($indent)+length($param_id)+length($value)+2;
                }
                
                $decode .= " ".$param_id.":".$value."  ";
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "4004") {
            # CORE_SET_CONFIG_RSP
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Status
            if (substr($payload,$byte_idx,2) ne "00") {
                $decode .= "   ".$red_oops.($status_code{substr($payload,$byte_idx,2)} || "???");
                $byte_idx += 2;
                
                # Number of parameters
                my $nb_params = hex(substr($payload,$byte_idx,2));
                $byte_idx += 2;
                
                foreach (1..$nb_params) {
                    $decode .= "\n".$indent.$red;
                    
                    my $param_id = substr($payload,$byte_idx,2);
                    $byte_idx += 2;
                    
                    if ($param_id eq "E3") {
                        # Device Extended E3 parameter
                        $param_id = substr($payload,$byte_idx,2);
                        $param_id = $devparam_E3{$param_id} || "?E3".$param_id."?";
                        $byte_idx += 2;
                    } elsif ($param_id eq "E4") {
                        # Device Extended E4 parameter
                        $param_id = substr($payload,$byte_idx,2);
                        $param_id = $devparam_E4{$param_id} || "?E4".$param_id."?";
                        $byte_idx += 2;
                    } elsif ($param_id eq "E5") {
                        # Device Extended E5 parameter
                        $param_id = substr($payload,$byte_idx,2);
                        $param_id = $devparam_E5{$param_id} || "?E4".$param_id."?";
                        $byte_idx += 2;
                    } else {
                        # UCI Device parameter
                        $param_id = $devparam{$param_id} || "?".$param_id."?";
                    }
                    
                    my $param_status = substr($payload,$byte_idx,2);
                    $byte_idx += 2;
                    
                    $decode .= " ".$param_id.":".($id_status{$param_status} || "???");
                }
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6007") {
            # CORE_GENERIC_ERROR_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Status
            if (substr($payload,$byte_idx,2) ne "00") {
                $decode .= "   ".$red_oops.($status_code{substr($payload,$byte_idx,2)} || "???");
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "2100") {
            # SESSION_INIT_CMD
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            $decode .= "\n".$indent.$brown;
            
            # Session ID
            $decode .= " Session ID:0x";
            $decode .= substr($payload,$byte_idx+6,2);
            $decode .= substr($payload,$byte_idx+4,2);
            $decode .= substr($payload,$byte_idx+2,2);
            $decode .= substr($payload,$byte_idx,2);
            $byte_idx += 8;
            
            # Session Type
            $decode .= "   Type:".($session_type{substr($payload,$byte_idx,2)} || "???");
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "2101") {
            # SESSION_DEINIT_CMD
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Session ID
            $decode .= "   Session ID:0x";
            $decode .= substr($payload,$byte_idx+6,2);
            $decode .= substr($payload,$byte_idx+4,2);
            $decode .= substr($payload,$byte_idx+2,2);
            $decode .= substr($payload,$byte_idx,2);
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6102") {
            # SESSION_STATUS_NTF
            
            $decode .= "\n".$indent.$brown;
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Session ID
            $decode .= " Session ID:0x";
            $decode .= substr($payload,$byte_idx+6,2);
            $decode .= substr($payload,$byte_idx+4,2);
            $decode .= substr($payload,$byte_idx+2,2);
            $decode .= substr($payload,$byte_idx,2);
            $byte_idx += 8;
            
            # Session Status
            $decode .= "   ".($session_state{substr($payload,$byte_idx,2)} || "???");
            $byte_idx += 2;
            
            # Session Reason
            $decode .= "   ".($session_reason{substr($payload,$byte_idx,2)} || "???");
            
            $decode .= $nocolor;
        }
        
        elsif (($mt_gid_oid eq "2103") || ($mt_gid_oid eq "4104")) {
            # SESSION_SET_APP_CONFIG_CMD or SESSION_GET_APP_CONFIG_RSP
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            if ($mt_gid_oid eq "2103") {
            # Session ID of SESSION_SET_APP_CONFIG_CMD
                $decode .= "   Session ID:0x";
                $decode .= substr($payload,$byte_idx+6,2);
                $decode .= substr($payload,$byte_idx+4,2);
                $decode .= substr($payload,$byte_idx+2,2);
                $decode .= substr($payload,$byte_idx,2);
                $byte_idx += 8;
            } else {
                # Skip Status of SESSION_GET_APP_CONFIG_RSP
                $byte_idx += 2;
            }
            
            $decode .= "\n".$indent.$brown;
            my $line_length = length($indent);
            
            # Number of parameters
            my $nb_params = hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            foreach (1..$nb_params) {
                my $param_id = substr($payload,$byte_idx,2);
                $byte_idx += 2;
                
                if ($param_id eq "E3") {
                    # Application Configuration Proprietary E3 parameters
                    $param_id = substr($payload,$byte_idx,2);
                    $param_id = $appparam_E3{$param_id} || "?E3".$param_id."?";
                    $byte_idx += 2;
                } elsif ($param_id eq "E4") {
                    # Application Configuration Proprietary E4 parameters
                    $param_id = substr($payload,$byte_idx,2);
                    $param_id = $appparam_E4{$param_id} || "?E4".$param_id."?";
                    $byte_idx += 2;
                } elsif ($param_id eq "E5") {
                    # Application Configuration Proprietary E5 parameters
                    $param_id = substr($payload,$byte_idx,2);
                    $param_id = $appparam_E5{$param_id} || "?E5".$param_id."?";
                    $byte_idx += 2;
                } else {
                    # UCI Application Configuration parameter
                    $param_id = $appparam{$param_id} || "?".$param_id."?";
                }
                
                my $param_length = hex(substr($payload,$byte_idx,2));
                $byte_idx += 2;
                
                # Calculate length for indent, space, param id and colon
                my $busy_space = length($indent)+length($param_id)+2;
                
                # Truncate the value if exceeds the size of terminal width
                my $value = (($param_length*2) > ($MAX_LINE_SIZE-$busy_space)) ? substr($payload,$byte_idx,$MAX_LINE_SIZE-$busy_space-3)."..." : substr($payload,$byte_idx,$param_length*2);
                $byte_idx += $param_length*2;
                
                # Check if decoding exceeds the size of terminal width
                $line_length += length($param_id)+length($value)+4;
                
                if ($line_length > $MAX_LINE_SIZE) {
                    # Add new line
                    $decode .= "\n".$indent;
                    $line_length = length($indent)+length($param_id)+length($value)+2;
                }
                
                $decode .= " ".$param_id.":".$value."  ";
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "4103") {
            # SESSION_SET_APP_CONFIG_RSP
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Status
            if (substr($payload,$byte_idx,2) ne "00") {
                $decode .= "   ".$red_oops.($status_code{substr($payload,$byte_idx,2)} || "???");
                $byte_idx += 2;
                
                # Number of parameters
                my $nb_params = hex(substr($payload,$byte_idx,2));
                $byte_idx += 2;
                
                foreach (1..$nb_params) {
                    $decode .= "\n".$indent.$red;
                    
                    my $param_id = substr($payload,$byte_idx,2);
                    $byte_idx += 2;
                    
                    if ($param_id eq "E3") {
                        # Application Configuration Proprietary E3 parameters
                        $param_id = substr($payload,$byte_idx,2);
                        $param_id = $appparam_E3{$param_id} || "?E3".$param_id."?";
                        $byte_idx += 2;
                    } elsif ($param_id eq "E4") {
                        # Application Configuration Proprietary E4 parameters
                        $param_id = substr($payload,$byte_idx,2);
                        $param_id = $appparam_E4{$param_id} || "?E4".$param_id."?";
                        $byte_idx += 2;
                    } elsif ($param_id eq "E5") {
                        # Application Configuration Proprietary E5 parameters
                        $param_id = substr($payload,$byte_idx,2);
                        $param_id = $appparam_E5{$param_id} || "?E5".$param_id."?";
                        $byte_idx += 2;
                    } else {
                        # UCI Application Configuration parameter
                        $param_id = $appparam{$param_id} || "?".$param_id."?";
                    }
                    
                    my $param_status = substr($payload,$byte_idx,2);
                    $byte_idx += 2;
                    
                    $decode .= " ".$param_id.":".($id_status{$param_status} || "???");
                }
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "2104") {
            # SESSION_GET_APP_CONFIG_CMD
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Session ID
            $decode .= "   Session ID:0x";
            $decode .= substr($payload,$byte_idx+6,2);
            $decode .= substr($payload,$byte_idx+4,2);
            $decode .= substr($payload,$byte_idx+2,2);
            $decode .= substr($payload,$byte_idx,2);
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "4105") {
            # SESSION_GET_COUNT_RSP
            
            # Put Byte index after Status
            my $byte_idx = 2;
            
            # Active Session Count
            my $session_count = hex(substr($payload,$byte_idx,2));
                
            $decode .= "   ".$session_count." active session".(($session_count > 1) ? "s" : "");
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "2106") {
            # SESSION_GET_STATE_CMD
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Session ID
            $decode .= "   Session ID:0x";
            $decode .= substr($payload,$byte_idx+6,2);
            $decode .= substr($payload,$byte_idx+4,2);
            $decode .= substr($payload,$byte_idx+2,2);
            $decode .= substr($payload,$byte_idx,2);
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "4106") {
            # SESSION_GET_STATE_RSP
            
            # Put Byte index after Status
            my $byte_idx = 2;
            
            # Session Status
            $decode .= "   ".($session_state{substr($payload,$byte_idx,2)} || "???");
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "2107") {
            # SESSION_UPDATE_CONTROLLER_MULTICAST_LIST_CMD
            
            $decode .= "\n".$indent.$brown;
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Session ID
            $decode .= " Session ID:0x";
            $decode .= substr($payload,$byte_idx+6,2);
            $decode .= substr($payload,$byte_idx+4,2);
            $decode .= substr($payload,$byte_idx+2,2);
            $decode .= substr($payload,$byte_idx,2);
            $byte_idx += 8;
            
            # Action
            $decode .= "   ".($update_action{substr($payload,$byte_idx,2)} || "???");
            $byte_idx += 2;
            
            # Number of controlees
            my $nb_controlees = hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            foreach (1..$nb_controlees) {
                $decode .= "\n".$indent.$red;
                
                $decode .= "   Short Addr:0x".substr($payload,$byte_idx+2,2).substr($payload,$byte_idx,2);
                $byte_idx += 4;
                
                $decode .= "   Sub-session ID:0x";
                $decode .= substr($payload,$byte_idx+6,2);
                $decode .= substr($payload,$byte_idx+4,2);
                $decode .= substr($payload,$byte_idx+2,2);
                $decode .= substr($payload,$byte_idx,2);
                $byte_idx += 8;
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6107") {
            # SESSION_UPDATE_CONTROLLER_MULTICAST_LIST_NTF
            
            $decode .= "\n".$indent.$brown;
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Session ID
            $decode .= " Session ID:0x";
            $decode .= substr($payload,$byte_idx+6,2);
            $decode .= substr($payload,$byte_idx+4,2);
            $decode .= substr($payload,$byte_idx+2,2);
            $decode .= substr($payload,$byte_idx,2);
            $byte_idx += 8;
            
            # Remaining multicast list size
            $decode .= "   Remaining multicat list size:".hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            # Number of controlees
            my $nb_controlees = hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            foreach (1..$nb_controlees) {
                $decode .= "\n".$indent.$red;
                    
                $decode .= "   MAC address:0x";
                $decode .= substr($payload,$byte_idx+2,2);
                $decode .= substr($payload,$byte_idx,2);
                $byte_idx += 4;
                
                $decode .= "   Sub-session ID:0x";
                $decode .= substr($payload,$byte_idx+6,2);
                $decode .= substr($payload,$byte_idx+4,2);
                $decode .= substr($payload,$byte_idx+2,2);
                $decode .= substr($payload,$byte_idx,2);
                $byte_idx += 8;
                
                $decode .= "   ".($update_status{substr($payload,$byte_idx,2)} || "???");
                $byte_idx += 2;
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "2108") {
            # SESSION_UPDATE_ACTIVE_ROUNDS_ANCHOR_CMD
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Session ID
            $decode .= "   Session ID:0x";
            $decode .= substr($payload,$byte_idx+6,2);
            $decode .= substr($payload,$byte_idx+4,2);
            $decode .= substr($payload,$byte_idx+2,2);
            $decode .= substr($payload,$byte_idx,2);
            $byte_idx += 8;
            
            $decode .= "\n".$indent.$brown."   Ranging Round Index:";
            my $line_length = length($indent)+23;
            
            # Number of active ranging rounds
            my $nb_rounds = hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            foreach (1..$nb_rounds) {
                my $round_idx = sprintf("%d",hex(substr($payload,$byte_idx,2)));
                $byte_idx += 2;
                
                my $round_role = ($device_role{substr($payload,$byte_idx,2)} || "???");
                $byte_idx += 2;
                
                # Check if decoding exceeds the size of terminal width
                $line_length += length($round_idx)+length($round_role)+4;
                
                if ($line_length > $MAX_LINE_SIZE) {
                    # Add new line
                    $decode .= "\n".$indent."                       ";
                    $line_length = length($indent)+23+length($round_idx)+1+length($round_role);
                }
                
                $decode .= $round_idx." ".$round_role."   ";
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "4108") {
            # SESSION_UPDATE_ACTIVE_ROUNDS_ANCHOR_RSP
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Status
            if (substr($payload,$byte_idx,2) ne "00") {
                $decode .= "   ".$red_oops.($status_code{substr($payload,$byte_idx,2)} || "???");
                $byte_idx += 2;
                
                # Number of ranging rounds
                my $nb_rounds = $payload_length-1;
                
                if ($nb_rounds > 0) {
                    $decode .= "\n".$indent.$red."   Ranging Round Index:";
                    my $line_length = length($indent)+23;
                    
                    foreach (1..$nb_rounds) {
                        my $round_idx = sprintf("%d",hex(substr($payload,$byte_idx,2)));
                        $byte_idx += 2;
                        
                        # Check if decoding exceeds the size of terminal width
                        $line_length += length($round_idx)+3;
                        
                        if ($line_length > $MAX_LINE_SIZE) {
                            # Add new line
                            $decode .= "\n".$indent."                       ";
                            $line_length = length($indent)+23+length($round_idx);
                        }
                        
                        $decode .= $round_idx."   ";
                    }
                }
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "2109") {
            # SESSION_UPDATE_ACTIVE_ROUNDS_RECEIVER_CMD
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Session ID
            $decode .= "   Session ID:0x";
            $decode .= substr($payload,$byte_idx+6,2);
            $decode .= substr($payload,$byte_idx+4,2);
            $decode .= substr($payload,$byte_idx+2,2);
            $decode .= substr($payload,$byte_idx,2);
            $byte_idx += 8;
            
            $decode .= "\n".$indent.$brown."   Ranging Round Index:";
            my $line_length = length($indent)+23;
            
            # Number of active ranging rounds
            my $nb_rounds = hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            foreach (1..$nb_rounds) {
                my $round_idx = sprintf("%d",hex(substr($payload,$byte_idx,2)));
                $byte_idx += 2;
                
                # Check if decoding exceeds the size of terminal width
                $line_length += length($round_idx)+3;
                
                if ($line_length > $MAX_LINE_SIZE) {
                    # Add new line
                    $decode .= "\n".$indent."                       ";
                    $line_length = length($indent)+23+length($round_idx);
                }
                
                $decode .= $round_idx."   ";
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "4109") {
            # SESSION_UPDATE_ACTIVE_ROUNDS_RECEIVER_RSP
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Status
            if (substr($payload,$byte_idx,2) ne "00") {
                $decode .= "   ".$red_oops.($status_code{substr($payload,$byte_idx,2)} || "???");
                $byte_idx += 2;
                
                # Number of ranging rounds
                my $nb_rounds = $payload_length-1;
                
                if ($nb_rounds > 0) {
                    $decode .= "\n".$indent.$red."   Ranging Round Index:";
                    my $line_length = length($indent)+23;
                    
                    foreach (1..$nb_rounds) {
                        my $round_idx = sprintf("%d",hex(substr($payload,$byte_idx,2)));
                        $byte_idx += 2;
                        
                        # Check if decoding exceeds the size of terminal width
                        $line_length += length($round_idx)+3;
                        
                        if ($line_length > $MAX_LINE_SIZE) {
                            # Add new line
                            $decode .= "\n".$indent."                       ";
                            $line_length = length($indent)+23+length($round_idx);
                        }
                        
                        $decode .= $round_idx."   ";
                    }
                }
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "2200") {
            # RANGE_START_CMD
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Session ID
            $decode .= "   Session ID:0x";
            $decode .= substr($payload,$byte_idx+6,2);
            $decode .= substr($payload,$byte_idx+4,2);
            $decode .= substr($payload,$byte_idx+2,2);
            $decode .= substr($payload,$byte_idx,2);
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6200") {
            # RANGE_DATA_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            $decode .= "\n".$indent.$brown;
            
            my $nb_meas = 0;
            
            # Sequence Counter
            my $seq_counter = hex(substr($payload,$byte_idx+6,2));
            $seq_counter = (256*$seq_counter) + hex(substr($payload,$byte_idx+4,2));
            $seq_counter = (256*$seq_counter) + hex(substr($payload,$byte_idx+2,2));
            $seq_counter = (256*$seq_counter) + hex(substr($payload,$byte_idx,2));
            $byte_idx += 8;
            
            $decode .= " Sequence Counter:".$seq_counter;
            
            # Session ID
            my $session_id = substr($payload,$byte_idx+6,2);
            $session_id .= substr($payload,$byte_idx+4,2);
            $session_id .= substr($payload,$byte_idx+2,2);
            $session_id .= substr($payload,$byte_idx,2);
            $byte_idx += 8;
            
            $decode .= "   Session ID:0x".$session_id;
            
            # RCR Indication (deprecated)
            #$decode .= "   ".($rcr_indication{substr($payload,$byte_idx,2)} || "???");
            $byte_idx += 2;
            
            $decode .= "\n".$indent.$brown;
            
            # Current Ranging Interval
            my $current_interval = hex(substr($payload,$byte_idx+6,2));
            $current_interval = (256*$current_interval) + hex(substr($payload,$byte_idx+4,2));
            $current_interval = (256*$current_interval) + hex(substr($payload,$byte_idx+2,2));
            $current_interval = (256*$current_interval) + hex(substr($payload,$byte_idx,2));
            $byte_idx += 8;
            
            $decode .= " Interval:".$current_interval."ms";
            
            # Ranging Measurement Type
            my $meas_type = substr($payload,$byte_idx,2);
            $byte_idx += 2;
            
            $decode .= "   Type:".($ranging_measurement_type{$meas_type} || "???");
            
            # RFU (1 byte)
            $byte_idx += 2;
            
            # MAC addressing mode
            my $mac_mode = substr($payload,$byte_idx,2);
            $byte_idx += 2;
            
            # RFU (8 byte)
            $byte_idx += 16;
            
            # Number of ranging measurements
            $nb_meas = hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            $csv_rangedata = "";
            $csv_ranging_type =  $meas_type;
            
            my $meas_idx = 0;
            my @csv_range_meas;
            
            foreach $meas_idx (1..$nb_meas) {
                $csv_range_meas[$meas_idx] = $meas_idx;
                
                $decode .= "\n".$indent.$brown;
                
                if ($device_msg ne "") {
                    $csv_range_meas[$meas_idx] .= $device_msg.";";
                }
                
                if ($meas_type eq "02") {
                    # Message Type
                    my $msg_type = substr($payload,$byte_idx,2);
                    $byte_idx += 2;
                    
                    $csv_range_meas[$meas_idx] .= ";0x".$msg_type;
                    
                    $decode .= "   ".($message_type{$msg_type} || "???");
                }
                
                # MAC Address
                my $mac_addr = 0x0000;
                if ($mac_mode eq "01") {
                    $mac_addr = substr($payload,$byte_idx+14,2);
                    $mac_addr .= substr($payload,$byte_idx+12,2);
                    $mac_addr .= substr($payload,$byte_idx+10,2);
                    $mac_addr .= substr($payload,$byte_idx+8,2);
                    $mac_addr .= substr($payload,$byte_idx+6,2);
                    $mac_addr .= substr($payload,$byte_idx+4,2);
                    $mac_addr .= substr($payload,$byte_idx+2,2);
                    $mac_addr .= substr($payload,$byte_idx,2);
                    $byte_idx += 16;
                } else {
                    $mac_addr = substr($payload,$byte_idx+2,2).substr($payload,$byte_idx,2);
                    $byte_idx += 4;
                }
                
                $csv_range_meas[$meas_idx] .= ";0x".$mac_addr;
                
                $decode .= "   Addr:0x".$mac_addr;
                
                # Frame Type or Status
                my $ft_status = substr($payload,$byte_idx,2);
                $byte_idx += 2;
                
                $csv_range_meas[$meas_idx] .= ";0x".$ft_status;
                
                if ($meas_type eq "00") {
                    # Frame Type
                    $decode .= "   ".($frame_type{$ft_status} || "???");
                }
                
                if ((($meas_type eq "01") or ($meas_type eq "02")) and ($ft_status ne "00")) {
                    # Status
                    $decode .= "   ".$red_oops.($status_code{$ft_status} || "???");
                    
                    if ($meas_type eq "01") {
                        # Skip following fields (15 bytes)
                        $byte_idx += 30;
                        
                        # Slot Index
                        my $slot_idx = hex(substr($payload,$byte_idx,2));
                        $byte_idx += 2;
                        
                        $csv_range_meas[$meas_idx] .= ";;;;;;;;;;;".$slot_idx;
                        
                        $decode .= "   Slot Idx:".$slot_idx;
                        
                        if ($mac_mode eq "00") {
                            # RFU (12 bytes)
                            $byte_idx += 24;
                        } else {
                            # RFU (6 bytes)
                            $byte_idx += 12;
                        }
                    } else {
                        # Skip following fields (33 bytes)
                        $byte_idx += 66;
                    }
                } else {
                    if ($meas_type eq "02") {
                        # Block Index
                        my $block_idx = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                        $byte_idx += 4;
                        
                        $csv_range_meas[$meas_idx] .= ";".$block_idx;
                        
                        $decode .= "   Block index:".$block_idx;
                        
                        # Round Index
                        my $round_idx = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                        $byte_idx += 4;
                        
                        $csv_range_meas[$meas_idx] .= ";".$round_idx;
                        
                        $decode .= "   Round index:".$round_idx;
                    }
                    
                    # Line of Sight
                    my $nlos = substr($payload,$byte_idx,2);
                    $byte_idx += 2;
                    
                    $csv_range_meas[$meas_idx] .= ";0x".$nlos;
                    
                    $decode .= "   ".($los_type{$nlos} || "???");
                    
                    if ($meas_type eq "01") {
                        # Distance
                        my $dist = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                        $byte_idx += 4;
                        
                        $csv_range_meas[$meas_idx] .= ";".$dist;
                        
                        $decode .= "   Dist:".$dist."cm";
                    }
                    
                    if (($meas_type eq "00") or ($meas_type eq "01")) {
                        # Angle of Arrival Azimuth (signed Q9.7 value)
                        my $aoa_azimuth = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                        $aoa_azimuth -= 0x10000 if ($aoa_azimuth > 32767);
                        $aoa_azimuth = $aoa_azimuth/128;
                        $byte_idx += 4;
                        
                        $csv_range_meas[$meas_idx] .= ";".sprintf("%.7f",$aoa_azimuth);
                        
                        $decode .= "   Azimuth:".sprintf("%.1f",$aoa_azimuth)."deg";
                        
                        # Angle of Arrival Azimuth FOM
                        my $aoa_azimuth_fom = hex(substr($payload,$byte_idx,2));
                        $byte_idx += 2;
                        
                        $csv_range_meas[$meas_idx] .= ";".$aoa_azimuth_fom;
                        
                        $decode .= " (FOM:".$aoa_azimuth_fom."%)";
                        
                        # Angle of Arrival Elevation (signed Q9.7 value)
                        my $aoa_elevation = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                        $aoa_elevation -= 0x10000 if ($aoa_elevation > 32767);
                        $aoa_elevation = $aoa_elevation/128;
                        $byte_idx += 4;
                        
                        $csv_range_meas[$meas_idx] .= ";".sprintf("%.7f",$aoa_elevation);
                        
                        $decode .= "   Elevation:".sprintf("%.1f",$aoa_elevation)."deg";
                        
                        # Angle of Arrival Elevation FOM
                        my $aoa_elevation_fom = hex(substr($payload,$byte_idx,2));
                        $byte_idx += 2;
                        
                        $csv_range_meas[$meas_idx] .= ";".$aoa_elevation_fom;
                        
                        $decode .= " (FOM:".$aoa_elevation_fom."%)";
                    }
                    
                    if ($meas_type eq "00") {
                        $decode .= "\n".$indent.$brown;
                        
                        # Timestamp
                        my $timestamp = hex(substr($payload,$byte_idx+14,2));
                        $timestamp = (256*$timestamp) + hex(substr($payload,$byte_idx+12,2));
                        $timestamp = (256*$timestamp) + hex(substr($payload,$byte_idx+10,2));
                        $timestamp = (256*$timestamp) + hex(substr($payload,$byte_idx+8,2));
                        $timestamp = (256*$timestamp) + hex(substr($payload,$byte_idx+6,2));
                        $timestamp = (256*$timestamp) + hex(substr($payload,$byte_idx+4,2));
                        $timestamp = (256*$timestamp) + hex(substr($payload,$byte_idx+2,2));
                        $timestamp = (256*$timestamp) + hex(substr($payload,$byte_idx,2));
                        $byte_idx += 16;
                        
                        $csv_range_meas[$meas_idx] .= ";".$timestamp;
                        
                        $decode .= "      Timestamp:".$timestamp;
                        
                        # Blink Frame Number
                        my $blink_frame_nb = hex(substr($payload,$byte_idx+6,2));
                        $blink_frame_nb = (256*$blink_frame_nb) + hex(substr($payload,$byte_idx+4,2));
                        $blink_frame_nb = (256*$blink_frame_nb) + hex(substr($payload,$byte_idx+2,2));
                        $blink_frame_nb = (256*$blink_frame_nb) + hex(substr($payload,$byte_idx,2));
                        $byte_idx += 8;
                        
                        $csv_range_meas[$meas_idx] .= ";".$blink_frame_nb;
                        
                        $decode .= "   Blink Frame Number:".$blink_frame_nb;
                        
                        if ($mac_mode eq "00") {
                            # RFU (12 bytes)
                            $byte_idx += 24;
                        } else {
                            # RFU (6 bytes)
                            $byte_idx += 12;
                        }
                        
                        # Device Specific Information
                        my $dev_spec_info_length = hex(substr($payload,$byte_idx,2));
                        $byte_idx += 2;
                        
                        if ($dev_spec_info_length > 0) {
                        $decode .= "\n".$indent.$brown."      Device Specific Data:";
                        
                        # Calculate space for indent and label
                        my $busy_space = length($indent)+27;
                        
                        # Truncate the data if exceeds the size of terminal width
                        my $dev_spec_info = (($dev_spec_info_length*2) > ($MAX_LINE_SIZE-$busy_space)) ? substr($payload,$byte_idx,$MAX_LINE_SIZE-$busy_space-3)."..." : substr($payload,$byte_idx,$dev_spec_info_length*2);
                        $byte_idx += $dev_spec_info_length*2;
                        
                        $decode .= $dev_spec_info;
                        }
                        
                        # Blink Payload Data
                        my $blink_data_length = hex(substr($payload,$byte_idx,2));
                        $byte_idx += 2;
                        
                        if ($blink_data_length > 0) {
                        $decode .= "\n".$indent.$brown."      Blink Payload Data:";
                        
                        # Calculate space for indent and label
                        my $busy_space = length($indent)+25;
                        
                        # Truncate the data if exceeds the size of terminal width
                        my $blink_data = (($blink_data_length*2) > ($MAX_LINE_SIZE-$busy_space)) ? substr($payload,$byte_idx,$MAX_LINE_SIZE-$busy_space-3)."..." : substr($payload,$byte_idx,$blink_data_length*2);
                        $byte_idx += $blink_data_length*2;
                        
                        $decode .= $blink_data;
                        }
                    }
                    
                    if ($meas_type eq "01") {
                        $decode .= "\n".$indent.$brown;
                        
                        # Angle of Arrival Destination Azimuth (signed Q9.7 value)
                        my $aoa_dest_azimuth = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                        $aoa_dest_azimuth -= 0x10000 if ($aoa_dest_azimuth > 32767);
                        $aoa_dest_azimuth = $aoa_dest_azimuth/128;
                        $byte_idx += 4;
                        
                        $csv_range_meas[$meas_idx] .= ";".sprintf("%.7f",$aoa_dest_azimuth);
                        
                        $decode .= "      Destination Azimuth:".sprintf("%.1f",$aoa_dest_azimuth)."deg";
                        
                        # Angle of Arrival Destination Azimuth FoM
                        my $aoa_dest_azimuth_fom = hex(substr($payload,$byte_idx,2));
                        $byte_idx += 2;
                        
                        $csv_range_meas[$meas_idx] .= ";".$aoa_dest_azimuth_fom;
                        
                        $decode .= " (FoM:".$aoa_dest_azimuth_fom."%)";
                        
                        # Angle of Arrival Destination Elevation (signed Q9.7 value)
                        my $aoa_dest_elevation = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                        $aoa_dest_elevation -= 0x10000 if ($aoa_dest_elevation > 32767);
                        $aoa_dest_elevation = $aoa_dest_elevation/128;
                        $byte_idx += 4;
                        
                        $csv_range_meas[$meas_idx] .= ";".sprintf("%.7f",$aoa_dest_elevation);
                        
                        $decode .= "   Destination Elevation:".sprintf("%.1f",$aoa_dest_elevation)."deg";
                        
                        # Angle of Arrival Destination Elevation FoM
                        my $aoa_dest_elevation_fom = hex(substr($payload,$byte_idx,2));
                        $byte_idx += 2;
                        
                        $csv_range_meas[$meas_idx] .= ";".$aoa_dest_elevation_fom;
                        
                        $decode .= " (FoM:".$aoa_dest_elevation_fom."%)";
                        
                        # Skip Slot Index
                        $byte_idx += 2;
                        
                        $csv_range_meas[$meas_idx] .= ";";
                        
                        if ($mac_mode eq "00") {
                            # RFU (12 bytes)
                            $byte_idx += 24;
                        } else {
                            # RFU (6 bytes)
                            $byte_idx += 12;
                        }
                    }
                    
                    if ($meas_type eq "02") {
                        $decode .= "\n".$indent.$brown;
                        
                        # TX Timestamp
                        my $tx_timestamp = hex(substr($payload,$byte_idx+14,2));
                        $tx_timestamp = (256*$tx_timestamp) + hex(substr($payload,$byte_idx+12,2));
                        $tx_timestamp = (256*$tx_timestamp) + hex(substr($payload,$byte_idx+10,2));
                        $tx_timestamp = (256*$tx_timestamp) + hex(substr($payload,$byte_idx+8,2));
                        $tx_timestamp = (256*$tx_timestamp) + hex(substr($payload,$byte_idx+6,2));
                        $tx_timestamp = (256*$tx_timestamp) + hex(substr($payload,$byte_idx+4,2));
                        $tx_timestamp = (256*$tx_timestamp) + hex(substr($payload,$byte_idx+2,2));
                        $tx_timestamp = (256*$tx_timestamp) + hex(substr($payload,$byte_idx,2));
                        $byte_idx += 16;
                        
                        $csv_range_meas[$meas_idx] .= ";".$tx_timestamp;
                        
                        $decode .= "      TX Timestamp:".$tx_timestamp;
                        
                        # RX Timestamp
                        my $rx_timestamp = hex(substr($payload,$byte_idx+14,2));
                        $rx_timestamp = (256*$rx_timestamp) + hex(substr($payload,$byte_idx+12,2));
                        $rx_timestamp = (256*$rx_timestamp) + hex(substr($payload,$byte_idx+10,2));
                        $rx_timestamp = (256*$rx_timestamp) + hex(substr($payload,$byte_idx+8,2));
                        $rx_timestamp = (256*$rx_timestamp) + hex(substr($payload,$byte_idx+6,2));
                        $rx_timestamp = (256*$rx_timestamp) + hex(substr($payload,$byte_idx+4,2));
                        $rx_timestamp = (256*$rx_timestamp) + hex(substr($payload,$byte_idx+2,2));
                        $rx_timestamp = (256*$rx_timestamp) + hex(substr($payload,$byte_idx,2));
                        $byte_idx += 16;
                        
                        $csv_range_meas[$meas_idx] .= ";".$rx_timestamp;
                        
                        $decode .= "   RX Timestamp:".$rx_timestamp;
                        
                        $decode .= "\n".$indent.$brown;
                        
                        # CFO Anchor
                        my $cfo_anchor = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                        $cfo_anchor -= 0x10000 if ($cfo_anchor > 32767);
                        $cfo_anchor = $cfo_anchor/128;
                        $byte_idx += 4;
                        
                        $csv_range_meas[$meas_idx] .= ";".$cfo_anchor;
                        
                        $decode .= "      CFO Anchor:".$cfo_anchor;
                        
                        # CFO
                        my $cfo = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                        $cfo -= 0x10000 if ($cfo > 32767);
                        $cfo = $cfo/128;
                        $byte_idx += 4;
                        
                        $csv_range_meas[$meas_idx] .= ";".$cfo;
                        
                        $decode .= "   CFO:".$cfo;
                        
                        $decode .= "\n".$indent.$brown;
                        
                        # Reply Time of Initiator
                        my $reply_time_initiator = hex(substr($payload,$byte_idx+6,2));
                        $reply_time_initiator = (256*$reply_time_initiator) + hex(substr($payload,$byte_idx+4,2));
                        $reply_time_initiator = (256*$reply_time_initiator) + hex(substr($payload,$byte_idx+2,2));
                        $reply_time_initiator = (256*$reply_time_initiator) + hex(substr($payload,$byte_idx,2));
                        $byte_idx += 8;
                        
                        $csv_range_meas[$meas_idx] .= ";".$reply_time_initiator;
                        
                        $decode .= "      Reply Time of Initiator:".$reply_time_initiator;
                        
                        # Reply Time of Responser
                        my $reply_time_responder = hex(substr($payload,$byte_idx+6,2));
                        $reply_time_responder = (256*$reply_time_responder) + hex(substr($payload,$byte_idx+4,2));
                        $reply_time_responder = (256*$reply_time_responder) + hex(substr($payload,$byte_idx+2,2));
                        $reply_time_responder = (256*$reply_time_responder) + hex(substr($payload,$byte_idx,2));
                        $byte_idx += 8;
                        
                        $csv_range_meas[$meas_idx] .= ";".$reply_time_responder;
                        
                        $decode .= "   and of Responder:".$reply_time_responder;
                    }
                }
            }
            
            # Vendor Specific Data
            my @csv_vs_ext_meas;
            my $vs_ext_main = "";
            my $vs_data_length = 0;
            
            if ($byte_idx < length($payload)) {
                $vs_data_length = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                $byte_idx += 4;
                
                if ($vs_data_length > 0) {
                    $decode .= "\n".$indent.$brown." Vendor Specific Data";
                    
                    foreach $meas_idx (1..$nb_meas) {
                        my $vs_ext_length = hex(substr($payload,$byte_idx,2));
                        $byte_idx += 2;
                        
                        if ($vs_ext_length > 0) {
                            $decode .= "\n".$indent.$brown;
                            
                            # RSSI (signed Q8.8)
                            my $rssi_rx1 = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                            $rssi_rx1 -= 0x10000 if ($rssi_rx1 > 32767);
                            $rssi_rx1 = $rssi_rx1/256;
                            $byte_idx += 4;
                            
                            my $rssi_rx2 = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                            $rssi_rx2 -= 0x10000 if ($rssi_rx2 > 32767);
                            $rssi_rx2 = $rssi_rx2/256;
                            $byte_idx += 4;
                            
                            $csv_vs_ext_meas[$meas_idx] = sprintf("%.8f",$rssi_rx1).";".sprintf("%.8f",$rssi_rx2);
                             
                            $decode .= "   RSSI RX1:".$rssi_rx1."   RSSI RX2:".$rssi_rx2;
                            
                            if ($meas_type eq "01") {
                                # Distance 2
                                my $dist_2 = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                                $byte_idx += 4;
                                
                                $csv_vs_ext_meas[$meas_idx] .= ";".$dist_2;
                                
                                $decode .= "   Dist 2:".$dist_2."cm";
                            }
                            
                            # PDoA Measurements
                            my $nb_pdoa_meas = hex(substr($payload,$byte_idx,2));
                            $byte_idx += 2;
                            
                            foreach my $idx (1..$nb_pdoa_meas) {
                                $decode .= "\n".$indent.$brown;
                                
                                if ($idx == 1) {
                                    $decode .= "   PDoA:";
                                } else {
                                    $decode .= "        ";
                                }
                                
                                # Phase Differences of Arrival (signed Q9.7 value)
                                my $pdoa = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                                $pdoa -= 0x10000 if ($pdoa > 32767);
                                $pdoa = $pdoa/128;
                                $byte_idx += 4;
                                
                                $csv_vs_ext_meas[$meas_idx] .= ";".sprintf("%.7f",$pdoa);
                                
                                $decode .= $pdoa."deg";
                                
                                # PDoA Index
                                my $pdoa_idx = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                                $byte_idx += 4;
                                
                                $csv_vs_ext_meas[$meas_idx] .= ";".$pdoa_idx;
                                
                                $decode .= "   Index:".$pdoa_idx;
                            }
                        }
                    }
                    
                    $decode .= "\n".$indent.$brown;
                    
                    # Antenna pair info
                    my $rx_pair = substr($payload,$byte_idx,2);
                    $byte_idx += 2;
                    
                    $vs_ext_main = $rx_pair;
                    
                    $decode .= "   Antenna pair:0x".$rx_pair;
                    
                    # Wifi-CoEx Status Code
                    $decode .= " ".($wifi_coex_status_code{substr($payload,$byte_idx,2)} || "???");
                    $byte_idx += 2;
                    
                    # Authentication Tag
                    my $auth_info_presence = substr($payload,$byte_idx,2);
                    $byte_idx += 2;
                    
                    if ($auth_info_presence eq "01") {
                        # Authentication Tag
                        my $auth_tag = substr($payload,$byte_idx,32);
                        $byte_idx += 32;
                        
                        $vs_ext_main .= ";".$auth_tag;
                        
                        $decode .= "   Authentication Tag:".$auth_tag;
                    } else {
                        $vs_ext_main .= ";";
                    }
                }
            }
            
            foreach $meas_idx (1..$nb_meas) {
                $csv_rangedata .= $seq_counter.";0x".$session_id.";0x".$meas_type;
                $csv_rangedata .= ";".$csv_range_meas[$meas_idx];
                
                if ($vs_data_length > 0) {
                    $csv_rangedata .= ";".$vs_ext_main;
                    $csv_rangedata .= ";".$csv_vs_ext_meas[$meas_idx];
                }
                
                $csv_rangedata .= "\n";
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "2201") {
            # RANGE_STOP_CMD
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Session ID
            $decode .= "   Session ID:0x";
            $decode .= substr($payload,$byte_idx+6,2);
            $decode .= substr($payload,$byte_idx+4,2);
            $decode .= substr($payload,$byte_idx+2,2);
            $decode .= substr($payload,$byte_idx,2);
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "2203") {
            # RANGE_GET_RANGING_COUNT_CMD
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Session ID
            $decode .= "   Session ID:0x";
            $decode .= substr($payload,$byte_idx+6,2);
            $decode .= substr($payload,$byte_idx+4,2);
            $decode .= substr($payload,$byte_idx+2,2);
            $decode .= substr($payload,$byte_idx,2);
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "4203") {
            # RANGE_GET_RANGING_COUNT_RSP
            
            # Put Byte index after Status
            my $byte_idx = 2;
            
            # Count
            my $count = hex(substr($payload,$byte_idx+6,2));
            $count = (256*$count)+hex(substr($payload,$byte_idx+4,2));
            $count = (256*$count)+hex(substr($payload,$byte_idx+2,2));
            $count = (256*$count)+hex(substr($payload,$byte_idx,2));
            
            $decode .= "   ".$count;
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "2204") {
            # BLINK_DATA_TX_CMD
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Session ID
            $decode .= "   Session ID:0x";
            $decode .= substr($payload,$byte_idx+6,2);
            $decode .= substr($payload,$byte_idx+4,2);
            $decode .= substr($payload,$byte_idx+2,2);
            $decode .= substr($payload,$byte_idx,2);
            
            $decode .= "\n".$indent.$brown;
            
            # Repetition Count
            $decode .= " Repetion count:".hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            my $app_data_length = hex(substr($payload,$byte_idx,2));
            
            # Calculate space for indent and short address and labels
            my $busy_space = length($indent)+28;
                
            # Truncate the data if exceeds the size of terminal width
            my $data = (($app_data_length*2) > ($MAX_LINE_SIZE-$busy_space)) ? substr($payload,$byte_idx,$MAX_LINE_SIZE-$busy_space-3)."..." : substr($payload,$byte_idx,($app_data_length*2));
            
            $decode .= "   Data:".$data;
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6204") {
            # BLINK_DATA_TX_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Session ID
            #$decode .= "   Session ID:0x";
            #$decode .= substr($payload,$byte_idx+6,2);
            #$decode .= substr($payload,$byte_idx+4,2);
            #$decode .= substr($payload,$byte_idx+2,2);
            #$decode .= substr($payload,$byte_idx,2);
            #$byte_idx += 8;
            
            # Status
            my $status = substr($payload,$byte_idx,2);
            $byte_idx += 2;
                
            if ($status ne "00") {
                $decode .= "   ".$red_oops.($status_code{$status} || "???");
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6220") {
            # RANGE_CCC_DATA_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Session ID
            $decode .= "   Session ID:0x";
            $decode .= substr($payload,$byte_idx+6,2);
            $decode .= substr($payload,$byte_idx+4,2);
            $decode .= substr($payload,$byte_idx+2,2);
            $decode .= substr($payload,$byte_idx,2);
            $byte_idx += 8;
            
            $decode .= "\n".$indent.$brown;
            
            # Ranging Status
            my $controlee_status = substr($payload,$byte_idx,1);
            my $controller_status = substr($payload,$byte_idx+1,1);
            $byte_idx += 2;
                
            if ($controlee_status ne "0") {
                $decode .= " ".$red_oops.($ccc_ranging_status{$controlee_status} || "???");
            } elsif ($controller_status ne "0") {
                $decode .= " ".$red_oops.($ccc_ranging_status{$controller_status} || "???");
            } else {
                # STS index
                my $sts_index = hex(substr($payload,$byte_idx+6,2));
                $sts_index = (256*$sts_index)+hex(substr($payload,$byte_idx+4,2));
                $sts_index = (256*$sts_index)+hex(substr($payload,$byte_idx+2,2));
                $sts_index = (256*$sts_index)+hex(substr($payload,$byte_idx,2));
                $byte_idx += 8;
                
                $decode .= " STS index:".$sts_index;
                
                # RR index
                my $rr_index = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                $byte_idx += 4;
                
                $decode .= "   RR index:".$rr_index;
                
                $decode .= "\n".$indent.$brown;
                
                # Distance
                my $dist = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                $byte_idx += 4;
                
                $decode .= " Dist:".$dist."cm";
                
                # Anchor FOM
                my $anchor_fom = hex(substr($payload,$byte_idx,2));
                $byte_idx += 2;
                    
                $decode .= "   Anchor FoM:".$anchor_fom;
                
                # Initiator FOM
                my $initiator_fom = hex(substr($payload,$byte_idx,2));
                $byte_idx += 2;
                    
                $decode .= "   Initiator FoM:".$initiator_fom;
                
                # CCM TAG
                $decode .= "   CCM TAG:".substr($payload,$byte_idx,16);
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "2221") {
            # RANGE_RESUME_CMD
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Session ID
            $decode .= "   Session ID:0x";
            $decode .= substr($payload,$byte_idx+6,2);
            $decode .= substr($payload,$byte_idx+4,2);
            $decode .= substr($payload,$byte_idx+2,2);
            $decode .= substr($payload,$byte_idx,2);
            $byte_idx += 8;
            
            $decode .= "\n".$indent.$brown;
            
            # STS index
            my $sts_index = hex(substr($payload,$byte_idx+6,2));
            $sts_index = (256*$sts_index)+hex(substr($payload,$byte_idx+4,2));
            $sts_index = (256*$sts_index)+hex(substr($payload,$byte_idx+2,2));
            $sts_index = (256*$sts_index)+hex(substr($payload,$byte_idx,2));
            $byte_idx += 8;
            
            $decode .= " STS index:".$sts_index;
            
            $decode .= $nocolor;
        }
        
        elsif (($mt_gid_oid eq "2D00") || ($mt_gid_oid eq "4D01")) {
            # TEST_CONFIG_SET_CMD or TEST_CONFIG_GET_RSP
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            if ($mt_gid_oid eq "2D00") {
            # Session ID of TEST_CONFIG_SET_CMD
                $decode .= "   Session ID:0x";
                $decode .= substr($payload,$byte_idx+6,2);
                $decode .= substr($payload,$byte_idx+4,2);
                $decode .= substr($payload,$byte_idx+2,2);
                $decode .= substr($payload,$byte_idx,2);
                $byte_idx += 8;
            } else {
                # Skip Status of SESSION_GET_APP_CONFIG_RSP
                $byte_idx += 2;
            }
            
            $decode .= "\n".$indent.$brown;
            my $line_length = length($indent);
            
            # Number of parameters
            my $nb_params = hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            foreach (1..$nb_params) {
                my $param_id = substr($payload,$byte_idx,2);
                $byte_idx += 2;
                
                if ($param_id eq "E5") {
                    # Test Configuration Proprietary E5 parameters
                    $param_id = substr($payload,$byte_idx,2);
                    $param_id = $testparam_E5{$param_id} || "?E5".$param_id."?";
                    $byte_idx += 2;
                } else {
                    # UCI Test Configuration parameter
                    $param_id = $testparam{$param_id} || "?".$param_id."?";
                }
                
                my $param_length = hex(substr($payload,$byte_idx,2));
                $byte_idx += 2;
                
                # Calculate length for indent, space, param id and colon
                my $busy_space = length($indent)+length($param_id)+2;
                
                # Truncate the value if exceeds the size of terminal width
                my $value = (($param_length*2) > ($MAX_LINE_SIZE-$busy_space)) ? substr($payload,$byte_idx,$MAX_LINE_SIZE-$busy_space-3)."..." : substr($payload,$byte_idx,$param_length*2);
                $byte_idx += $param_length*2;
                
                # Check if decoding exceeds the size of terminal width
                $line_length += length($param_id)+length($value)+4;
                
                if ($line_length > $MAX_LINE_SIZE) {
                    # Add new line
                    $decode .= "\n".$indent;
                    $line_length = length($indent)+length($param_id)+length($value)+2;
                }
                
                $decode .= " ".$param_id.":".$value."  ";
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "4D00") {
            # TEST_CONFIG_SET_RSP
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Status
            if (substr($payload,$byte_idx,2) ne "00") {
                $decode .= "   ".$red_oops.($status_code{substr($payload,$byte_idx,2)} || "???");
                $byte_idx += 2;
                
                # Number of parameters
                my $nb_params = hex(substr($payload,$byte_idx,2));
                $byte_idx += 2;
                
                foreach (1..$nb_params) {
                    $decode .= "\n".$indent.$red;
                    
                    my $param_id = substr($payload,$byte_idx,2);
                    $byte_idx += 2;
                    
                    if ($param_id eq "E5") {
                        # Test Configuration Proprietary E5 parameters
                        $param_id = substr($payload,$byte_idx,2);
                        $param_id = $testparam_E5{$param_id} || "?E5".$param_id."?";
                        $byte_idx += 2;
                    } else {
                        # UCI Test Configuration parameter
                        $param_id = $testparam{$param_id} || "?".$param_id."?";
                    }
                    
                    my $param_status = substr($payload,$byte_idx,2);
                    $byte_idx += 2;
                    
                    $decode .= " ".$param_id.":".($status_code{$param_status} || "???");
                }
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "2D01") {
            # TEST_CONFIG_GET_CMD
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Session ID
            $decode .= "   Session ID:0x";
            $decode .= substr($payload,$byte_idx+6,2);
            $decode .= substr($payload,$byte_idx+4,2);
            $decode .= substr($payload,$byte_idx+2,2);
            $decode .= substr($payload,$byte_idx,2);
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "2D02") {
            # TEST_PERIODIC_TX_CMD
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            $decode .= "\n".$indent.$brown;
            
            my $psdu_data_size = length($payload);
            
            # Calculate space for indent and short address and labels
            my $busy_space = length($indent)+6;
                
            # Truncate the data if exceeds the size of terminal width
            my $data = ($psdu_data_size > ($MAX_LINE_SIZE-$busy_space)) ? substr($payload,$byte_idx,$MAX_LINE_SIZE-$busy_space-3)."..." : substr($payload,$byte_idx,$psdu_data_size);
            
            $decode .= " PSDU:".$data;
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6D02") {
            # TEST_PERIODIC_TX_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Status
            my $status = substr($payload,$byte_idx,2);
            $byte_idx += 2;
                
            if ($status ne "00") {
                $decode .= "   ".$red_oops.($status_code{$status} || "???");
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "2D03") {
            # TEST_PER_RX_CMD
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            $decode .= "\n".$indent.$brown;
            
            my $psdu_data_size = length($payload);
            
            # Calculate space for indent and short address and labels
            my $busy_space = length($indent)+6;
                
            # Truncate the data if exceeds the size of terminal width
            my $data = ($psdu_data_size > ($MAX_LINE_SIZE-$busy_space)) ? substr($payload,$byte_idx,$MAX_LINE_SIZE-$busy_space-3)."..." : substr($payload,$byte_idx,$psdu_data_size);
            
            $decode .= " PSDU:".$data;
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6D03") {
            # TEST_PER_RX_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Status
            my $status = substr($payload,$byte_idx,2);
            $byte_idx += 2;
                
            if ($status ne "00") {
                $decode .= "   ".$red_oops.($status_code{$status} || "???");
            }
            
            $decode .= "\n".$indent.$brown;
            
            # Attempts
            my $attempts = hex(substr($payload,$byte_idx+6,2));
            $attempts = (256*$attempts)+hex(substr($payload,$byte_idx+4,2));
            $attempts = (256*$attempts)+hex(substr($payload,$byte_idx+2,2));
            $attempts = (256*$attempts)+hex(substr($payload,$byte_idx,2));
            $byte_idx += 8;
            
            $decode .= " Attempts:".$attempts;
            
            # ACQ_DETECT
            my $acq_detect = hex(substr($payload,$byte_idx+6,2));
            $acq_detect = (256*$acq_detect)+hex(substr($payload,$byte_idx+4,2));
            $acq_detect = (256*$acq_detect)+hex(substr($payload,$byte_idx+2,2));
            $acq_detect = (256*$acq_detect)+hex(substr($payload,$byte_idx,2));
            $byte_idx += 8;
            
            $decode .= "   Acq detected:".$acq_detect;
            
            # ACQ_REJECT
            my $acq_reject = hex(substr($payload,$byte_idx+6,2));
            $acq_reject = (256*$acq_reject)+hex(substr($payload,$byte_idx+4,2));
            $acq_reject = (256*$acq_reject)+hex(substr($payload,$byte_idx+2,2));
            $acq_reject = (256*$acq_reject)+hex(substr($payload,$byte_idx,2));
            $byte_idx += 8;
            
            $decode .= "   Acq rejected:".$acq_reject;
            
            # RX_FAIL
            my $rx_fail = hex(substr($payload,$byte_idx+6,2));
            $rx_fail = (256*$rx_fail)+hex(substr($payload,$byte_idx+4,2));
            $rx_fail = (256*$rx_fail)+hex(substr($payload,$byte_idx+2,2));
            $rx_fail = (256*$rx_fail)+hex(substr($payload,$byte_idx,2));
            $byte_idx += 8;
            
            $decode .= "   RX failed:".$rx_fail;
            
            $decode .= "\n".$indent.$brown;
            
            # SYNC_CIR_READY
            my $sync_cir_ready = hex(substr($payload,$byte_idx+6,2));
            $sync_cir_ready = (256*$sync_cir_ready)+hex(substr($payload,$byte_idx+4,2));
            $sync_cir_ready = (256*$sync_cir_ready)+hex(substr($payload,$byte_idx+2,2));
            $sync_cir_ready = (256*$sync_cir_ready)+hex(substr($payload,$byte_idx,2));
            $byte_idx += 8;
            
            $decode .= " Sync CIR ready:".$sync_cir_ready;
            
            # SFD_FAIL
            my $sfd_fail = hex(substr($payload,$byte_idx+6,2));
            $sfd_fail = (256*$sfd_fail)+hex(substr($payload,$byte_idx+4,2));
            $sfd_fail = (256*$sfd_fail)+hex(substr($payload,$byte_idx+2,2));
            $sfd_fail = (256*$sfd_fail)+hex(substr($payload,$byte_idx,2));
            $byte_idx += 8;
            
            $decode .= "   SFD failed:".$sfd_fail;
            
            # SFD_FOUND
            my $sfd_found = hex(substr($payload,$byte_idx+6,2));
            $sfd_found = (256*$sfd_found)+hex(substr($payload,$byte_idx+4,2));
            $sfd_found = (256*$sfd_found)+hex(substr($payload,$byte_idx+2,2));
            $sfd_found = (256*$sfd_found)+hex(substr($payload,$byte_idx,2));
            $byte_idx += 8;
            
            $decode .= "   SFD found:".$sfd_found;
            
            $decode .= "\n".$indent.$brown;
            
            # PHR_DEC_ERROR
            my $phr_dec_error = hex(substr($payload,$byte_idx+6,2));
            $phr_dec_error = (256*$phr_dec_error) + hex(substr($payload,$byte_idx+4,2));
            $phr_dec_error = (256*$phr_dec_error) + hex(substr($payload,$byte_idx+2,2));
            $phr_dec_error = (256*$phr_dec_error) + hex(substr($payload,$byte_idx,2));
            $byte_idx += 8;
            
            $decode .= " PHR Dec errors:".$phr_dec_error;
            
            # PHR_BIT_ERROR
            my $phr_bit_error = hex(substr($payload,$byte_idx+6,2));
            $phr_bit_error = (256*$phr_bit_error)+hex(substr($payload,$byte_idx+4,2));
            $phr_bit_error = (256*$phr_bit_error)+hex(substr($payload,$byte_idx+2,2));
            $phr_bit_error = (256*$phr_bit_error)+hex(substr($payload,$byte_idx,2));
            $byte_idx += 8;
            
            $decode .= "   PHR Bit errors:".$phr_bit_error;
            
            # PSDU_DEC_ERROR
            my $psdu_dec_error = hex(substr($payload,$byte_idx+6,2));
            $psdu_dec_error = (256*$psdu_dec_error)+hex(substr($payload,$byte_idx+4,2));
            $psdu_dec_error = (256*$psdu_dec_error)+hex(substr($payload,$byte_idx+2,2));
            $psdu_dec_error = (256*$psdu_dec_error)+hex(substr($payload,$byte_idx,2));
            $byte_idx += 8;
            
            $decode .= "   PSDU Dec errors:".$psdu_dec_error;
            
            # PSDU_BIT_ERROR
            my $psdu_bit_error = hex(substr($payload,$byte_idx+6,2));
            $psdu_bit_error = (256*$psdu_bit_error)+hex(substr($payload,$byte_idx+4,2));
            $psdu_bit_error = (256*$psdu_bit_error)+hex(substr($payload,$byte_idx+2,2));
            $psdu_bit_error = (256*$psdu_bit_error)+hex(substr($payload,$byte_idx,2));
            $byte_idx += 8;
            
            $decode .= "   PSDU Bit errors:".$psdu_bit_error;
            
            $decode .= "\n".$indent.$brown;
            
            # STS_FOUND
            my $sts_found = hex(substr($payload,$byte_idx+6,2));
            $sts_found = (256*$sts_found)+hex(substr($payload,$byte_idx+4,2));
            $sts_found = (256*$sts_found)+hex(substr($payload,$byte_idx+2,2));
            $sts_found = (256*$sts_found)+hex(substr($payload,$byte_idx,2));
            $byte_idx += 8;
            
            $decode .= " STS detected:".$sts_found;
            
            # EOF
            my $eof = hex(substr($payload,$byte_idx+6,2));
            $eof = (256*$eof)+hex(substr($payload,$byte_idx+4,2));
            $eof = (256*$eof)+hex(substr($payload,$byte_idx+2,2));
            $eof = (256*$eof)+hex(substr($payload,$byte_idx,2));
            $byte_idx += 8;
            
            $decode .= " End of Frame triggered:".$eof;
            
            # Vendor Specific Data
            if ($byte_idx < length($payload)) {
                my $vs_data_length = hex(substr($payload,$byte_idx,2));
                $byte_idx += 2;
                
                if ($vs_data_length > 0) {
                    $decode .= "\n".$indent.$brown." Vendor Specific Data";
                    
                    $decode .= "\n".$indent.$brown;
                    
                    # RSSI (signed Q8.8)
                    my $rssi_rx1 = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                    $rssi_rx1 -= 0x10000 if ($rssi_rx1 > 32767);
                    $rssi_rx1 = $rssi_rx1/256;
                    $byte_idx += 4;
                    
                    my $rssi_rx2 = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                    $rssi_rx2 -= 0x10000 if ($rssi_rx2 > 32767);
                    $rssi_rx2 = $rssi_rx2/256;
                    $byte_idx += 4;
                    
                    $decode .= "   RSSI RX1:".$rssi_rx1."   RSSI RX2:".$rssi_rx2;
                    
                    $decode .= "\n".$indent.$brown;
                    
                    # SNR_RX (signed Q8.8)
                    my $snr_rx1 = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                    $snr_rx1 -= 0x10000 if ($snr_rx1 > 32767);
                    $snr_rx1 = $snr_rx1/256;
                    $byte_idx += 4;
                    
                    my $snr_rx2 = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                    $snr_rx2 -= 0x10000 if ($snr_rx2 > 32767);
                    $snr_rx2 = $snr_rx2/256;
                    $byte_idx += 4;
                    
                    $decode .= "   SNR RX1:".$snr_rx1."   SNR RX2:".$snr_rx2;
                    
                    $decode .= "\n".$indent.$brown;
                    
                    # RX CFO Estimation
                    my $rx_cfo_est = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                    $rx_cfo_est -= 0x10000 if ($rx_cfo_est > 32767);
                    $byte_idx += 4;
                    
                    $decode .= "   RX CFO:".$rx_cfo_est;
                }
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6D05") {
            # TEST_RX_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Status
            my $status = substr($payload,$byte_idx,2);
            $byte_idx += 2;
            
            if ($status ne "00") {
                $decode .= "   ".$red_oops.($status_code{$status} || "???").$nocolor;
            }
            
            $decode .= "\n".$indent.$brown;
            
            # RX Done Timestamp Integer
            my $ts_int = hex(substr($payload,$byte_idx+6,2));
            $ts_int = (256*$ts_int)+hex(substr($payload,$byte_idx+4,2));
            $ts_int = (256*$ts_int)+hex(substr($payload,$byte_idx+2,2));
            $ts_int = (256*$ts_int)+hex(substr($payload,$byte_idx,2));
            $byte_idx += 8;
            
            # RX Done Timestamp Fractional
            my $ts_frac = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
            $byte_idx += 4;
            
            $decode .= " Timestamp:".$ts_int.".".sprintf("%0.3u",$ts_frac);
            
            $decode .= "\n".$indent.$brown;
            
            # Angles of Arrival (signed Q9.7 value)
            my $aoa_azimuth = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
            $aoa_azimuth -= 0x10000 if ($aoa_azimuth > 32767);
            $aoa_azimuth = $aoa_azimuth/128;
            $byte_idx += 4;
            
            my $aoa_elevation = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
            $aoa_elevation -= 0x10000 if ($aoa_elevation > 32767);
            $aoa_elevation = $aoa_elevation/128;
            $byte_idx += 4;
            
            $decode .= " AoA Azimuth:".$aoa_azimuth."   AoA Elevation:".$aoa_elevation;
            
            $decode .= "\n".$indent.$brown;
            
            # ToA Gap
            $decode .= " ToA Gap:".hex(substr($payload,$byte_idx,2))."ns";
            $byte_idx += 2;
            
            $decode .= "\n".$indent.$brown;
            
            # Physical Header
            $decode .= " PHR:0x".substr($payload,$byte_idx+2,2).substr($payload,$byte_idx,2);
            $byte_idx += 4;
            
            $decode .= "\n".$indent.$brown;
            
            # PSDU Data
            my $psdu_data_length = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
            $byte_idx += 4;
            
            if ($psdu_data_length > 0) {
                # Calculate space for indent and short address and labels
                my $busy_space = length($indent)+6;
                
                # Truncate the data if exceeds the size of terminal width
                my $data = (($psdu_data_length*2) > ($MAX_LINE_SIZE-$busy_space)) ? substr($payload,$byte_idx,$MAX_LINE_SIZE-$busy_space-3)."..." : substr($payload,$byte_idx,$psdu_data_length*2);
                $byte_idx += $psdu_data_length*2;
            
                $decode .= " PSDU:".$data;
            } else {
                $decode .= " no PSDU";
            }
            
            # Vendor Specific Data
            if ($byte_idx < length($payload)) {
                my $vs_data_length = hex(substr($payload,$byte_idx,2));
                $byte_idx += 2;
                
                if ($vs_data_length > 0) {
                    $decode .= "\n".$indent.$brown." Vendor Specific Data";
                    
                    $decode .= "\n".$indent.$brown;
                    
                    # First path antenna
                    my $rx_toa_first_path = ((substr($payload,$byte_idx,2) eq "01") ? "RX2" : "RX1");
                    $byte_idx += 2;
                    
                    $decode .= "   First path:".$rx_toa_first_path;
                    
                    $decode .= "\n".$indent.$brown;
                    
                    # RSSI (signed Q8.8 value)
                    my $rssi_rx1 = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                    $rssi_rx1 -= 0x10000 if ($rssi_rx1 > 32767);
                    $rssi_rx1 = $rssi_rx1/256;
                    $byte_idx += 4;
                    
                    my $rssi_rx2 = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                    $rssi_rx2 -= 0x10000 if ($rssi_rx2 > 32767);
                    $rssi_rx2 = $rssi_rx2/256;
                    $byte_idx += 4;
                    
                    $decode .= "   RSSI RX1:".$rssi_rx1."   RSSI RX2:".$rssi_rx2;
                    
                    $decode .= "\n".$indent.$brown;
                    
                    # First Path Index (unsigned 16-bits value)
                    my $first_path_index_rx1 = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                    $byte_idx += 4;
                    
                    my $first_path_index_rx2 = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                    $byte_idx += 4;
                    
                    $decode .= "   First Path Index RX1:".$first_path_index_rx1."   First Path Index RX2:".$first_path_index_rx2;
                    
                    $decode .= "\n".$indent.$brown;
                    
                    # Max Path Index (unsigned 16-bits value)
                    my $max_path_index_rx1 = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                    $byte_idx += 4;
                    
                    my $max_path_index_rx2 = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                    $byte_idx += 4;
                    
                    $decode .= "   Max Path Index RX1:".$max_path_index_rx1."   Max Path Index RX2:".$max_path_index_rx2;
                    
                    $decode .= "\n".$indent.$brown;
                    
                    # SNR main path
                    $decode .= "   SNR Main path RX1:".hex(substr($payload,$byte_idx,2))."dB   SNR Main path RX2:".hex(substr($payload,$byte_idx,2))."dB";
                    $byte_idx += 4;
                    
                    $decode .= "\n".$indent.$brown;
                    
                    # SNR first path
                    $decode .= "   SNR First path RX1:".hex(substr($payload,$byte_idx,2))."dB   SNR First path RX2:".hex(substr($payload,$byte_idx,2))."dB";
                    $byte_idx += 4;
                    
                    # PDoA Measurements
                    my $nb_pdoa_meas = hex(substr($payload,$byte_idx,2));
                    $byte_idx += 2;
                    
                    foreach my $idx (1..$nb_pdoa_meas) {
                        $decode .= "\n".$indent.$brown;
                        
                        if ($idx == 1) {
                            $decode .= "   PDoA:";
                        } else {
                            $decode .= "        ";
                        }
                        
                        # Phase Differences of Arrival (signed Q9.7 value)
                        my $pdoa = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                        $pdoa -= 0x10000 if ($pdoa > 32767);
                        $pdoa = $pdoa/128;
                        $byte_idx += 4;
                        
                        $decode .= sprintf("%+07.2f",$pdoa)."deg";
                        
                        # PDoA Index
                        my $pdoa_idx = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                        $byte_idx += 4;
                        
                        $decode .= "   Index:".$pdoa_idx;
                    }
                }
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "2D06") {
            # TEST_LOOPBACK_CMD
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            $decode .= "\n".$indent.$brown;
            
            my $psdu_data_size = length($payload);
            
            # Calculate space for indent and short address and labels
            my $busy_space = length($indent)+6;
                
            # Truncate the data if exceeds the size of terminal width
            my $data = ($psdu_data_size > ($MAX_LINE_SIZE-$busy_space)) ? substr($payload,$byte_idx,$MAX_LINE_SIZE-$busy_space-3)."..." : substr($payload,$byte_idx,$psdu_data_size);
            
            $decode .= " PSDU:".$data;
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6D06") {
            # TEST_LOOPBACK_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Status
            my $status = substr($payload,$byte_idx,2);
            $byte_idx += 2;
            
            if ($status ne "00") {
                $decode .= "   ".$red_oops.($status_code{$status} || "???").$nocolor;
            }
            
            $decode .= "\n".$indent.$brown;
            
            # TX Done Timestamp Integer
            my $tx_ts_int = hex(substr($payload,$byte_idx+6,2));
            $tx_ts_int = (256*$tx_ts_int)+hex(substr($payload,$byte_idx+4,2));
            $tx_ts_int = (256*$tx_ts_int)+hex(substr($payload,$byte_idx+2,2));
            $tx_ts_int = (256*$tx_ts_int)+hex(substr($payload,$byte_idx,2));
            $byte_idx += 8;
            
            # TX Done Timestamp Fractional
            my $tx_ts_frac = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
            $byte_idx += 4;
            
            $decode .= " TX Timestamp:".$tx_ts_int.".".sprintf("%0.3u",$tx_ts_frac);
            
            # RX Done Timestamp Integer
            my $rx_ts_int = hex(substr($payload,$byte_idx+6,2));
            $rx_ts_int = (256*$rx_ts_int)+hex(substr($payload,$byte_idx+4,2));
            $rx_ts_int = (256*$rx_ts_int)+hex(substr($payload,$byte_idx+2,2));
            $rx_ts_int = (256*$rx_ts_int)+hex(substr($payload,$byte_idx,2));
            $byte_idx += 8;
            
            # RX Done Timestamp Fractional
            my $rx_ts_frac = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
            $byte_idx += 4;
            
            $decode .= "   RX Timestamp:".$rx_ts_int.".".sprintf("%0.3u",$rx_ts_frac);
            
            $decode .= "\n".$indent.$brown;
            
            # Angles of Arrival (signed Q9.7 value)
            my $aoa_azimuth = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
            $aoa_azimuth -= 0x10000 if ($aoa_azimuth > 32767);
            $aoa_azimuth = $aoa_azimuth/128;
            $byte_idx += 4;
            
            my $aoa_elevation = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
            $aoa_elevation -= 0x10000 if ($aoa_elevation > 32767);
            $aoa_elevation = $aoa_elevation/128;
            $byte_idx += 4;
            
            $decode .= " AoA Azimuth:".$aoa_azimuth."   AoA Elevation:".$aoa_elevation;
            
            $decode .= "\n".$indent.$brown;
            
            # Physical Header
            $decode .= " PHR:0x".substr($payload,$byte_idx+2,2).substr($payload,$byte_idx,2);
            $byte_idx += 4;
            
            $decode .= "\n".$indent.$brown;
            
            # PSDU Data
            my $psdu_data_length = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
            $byte_idx += 4;
            
            if ($psdu_data_length > 0) {
                # Calculate space for indent and short address and labels
                my $busy_space = length($indent)+6;
                
                # Truncate the data if exceeds the size of terminal width
                my $data = (($psdu_data_length*2) > ($MAX_LINE_SIZE-$busy_space)) ? substr($payload,$byte_idx,$MAX_LINE_SIZE-$busy_space-3)."..." : substr($payload,$byte_idx,$psdu_data_length*2);
                $byte_idx += $psdu_data_length*2;
                
                $decode .= " PSDU:".$data;
            }
            
            # Vendor Specific Data
            if ($byte_idx < length($payload)) {
                my $vs_data_length = hex(substr($payload,$byte_idx,2));
                $byte_idx += 2;
                
                if ($vs_data_length > 0) {
                    $decode .= "\n".$indent.$brown." Vendor Specific Data";
                    
                    $decode .= "\n".$indent.$brown;
                    
                    # First path antenna
                    my $rx_toa_first_path = ((substr($payload,$byte_idx,2) eq "01") ? "RX2" : "RX1");
                    $byte_idx += 2;
                    
                    $decode .= "   First path:".$rx_toa_first_path;
                    
                    $decode .= "\n".$indent.$brown;
                    
                    # RSSI (signed Q8.8 value)
                    my $rssi_rx1 = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                    $rssi_rx1 -= 0x10000 if ($rssi_rx1 > 32767);
                    $rssi_rx1 = $rssi_rx1/256;
                    $byte_idx += 4;
                    
                    my $rssi_rx2 = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                    $rssi_rx2 -= 0x10000 if ($rssi_rx2 > 32767);
                    $rssi_rx2 = $rssi_rx2/256;
                    $byte_idx += 4;
                    
                    $decode .= "   RSSI RX1:".$rssi_rx1."   RSSI RX2:".$rssi_rx2;
                    
                    $decode .= "\n".$indent.$brown;
                    
                    # First Path Index (unsigned 16-bits value)
                    my $first_path_index_rx1 = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                    $byte_idx += 4;
                    
                    my $first_path_index_rx2 = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                    $byte_idx += 4;
                    
                    $decode .= "   First Path Index RX1:".$first_path_index_rx1."   First Path Index RX2:".$first_path_index_rx2;
                    
                    $decode .= "\n".$indent.$brown;
                    
                    # Max Path Index (unsigned 16-bits value)
                    my $max_path_index_rx1 = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                    $byte_idx += 4;
                    
                    my $max_path_index_rx2 = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                    $byte_idx += 4;
                    
                    $decode .= "   Max Path Index RX1:".$max_path_index_rx1."   Max Path Index RX2:".$max_path_index_rx2;
                    
                    $decode .= "\n".$indent.$brown;
                    
                    # SNR main path
                    $decode .= "   SNR Main path RX1:".hex(substr($payload,$byte_idx,2))."dB   SNR Main path RX2:".hex(substr($payload,$byte_idx,2))."dB";
                    $byte_idx += 4;
                    
                    $decode .= "\n".$indent.$brown;
                    
                    # SNR first path
                    $decode .= "   SNR First path RX1:".hex(substr($payload,$byte_idx,2))."dB   SNR First path RX2:".hex(substr($payload,$byte_idx,2))."dB";
                    $byte_idx += 4;
                    
                    $decode .= "\n".$indent.$brown;
                    
                    # SNR average
                    my $snr_avg_rx1 = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                    $snr_avg_rx1 -= 0x10000 if ($snr_avg_rx1 > 32767);
                    $snr_avg_rx1 = $snr_avg_rx1/256;
                    $byte_idx += 4;
                    
                    my $snr_avg_rx2 = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                    $snr_avg_rx2 -= 0x10000 if ($snr_avg_rx2 > 32767);
                    $snr_avg_rx2 = $snr_avg_rx2/256;
                    $byte_idx += 4;
                    
                    $decode .= "   SNR average RX1:".$snr_avg_rx1."dB   SNR average RX2:".$snr_avg_rx2."dB";
                    
                    # PDoA Measurements
                    my $nb_pdoa_meas = hex(substr($payload,$byte_idx,2));
                    $byte_idx += 2;
                    
                    foreach my $idx (1..$nb_pdoa_meas) {
                        $decode .= "\n".$indent.$brown;
                        
                        if ($idx == 1) {
                            $decode .= "   PDoA:";
                        } else {
                            $decode .= "        ";
                        }
                        
                        # Phase Differences of Arrival (signed Q9.7 value)
                        my $pdoa = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                        $pdoa -= 0x10000 if ($pdoa > 32767);
                        $pdoa = $pdoa/128;
                        $byte_idx += 4;
                        
                        $decode .= sprintf("%+07.2f",$pdoa)."deg";
                        
                        # PDoA Index
                        my $pdoa_idx = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                        $byte_idx += 4;
                        
                        $decode .= "   Index:".$pdoa_idx;
                    }
                }
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6D08") {
            # TEST_SS_TWR_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Status
            my $status = substr($payload,$byte_idx,2);
            $byte_idx += 2;
            
            if ($status ne "00") {
                $decode .= "   ".$red_oops.($status_code{$status} || "???").$nocolor;
            } else {
                # Measurement
                my $meas = hex(substr($payload,$byte_idx+6,2));
                $meas = (256*$meas)+hex(substr($payload,$byte_idx+4,2));
                $meas = (256*$meas)+hex(substr($payload,$byte_idx+2,2));
                $meas = (256*$meas)+hex(substr($payload,$byte_idx,2));
                $byte_idx += 8;
                
                $decode .= "   Meas:".$meas;
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6900") {
            # DATA_CREDIT_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Session ID
            $decode .= "   Session ID:0x";
            $decode .= substr($payload,$byte_idx+6,2);
            $decode .= substr($payload,$byte_idx+4,2);
            $decode .= substr($payload,$byte_idx+2,2);
            $decode .= substr($payload,$byte_idx,2);
            $byte_idx += 8;
            
            # Status
            my $status = substr($payload,$byte_idx,2);
            $byte_idx += 2;
            
            if ($status ne "00") {
                $decode .= "\n".$indent." ".$red_oops.($status_code{$status} || "???");
            }
            
            # Number of credits
            my $nb_credits = hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            $decode .= "\n".$indent.$brown."   Credits available:".$nb_credits;
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6901") {
            # DATA_TRANSMISSION_STATUS_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Session ID
            $decode .= "   Session ID:0x";
            $decode .= substr($payload,$byte_idx+6,2);
            $decode .= substr($payload,$byte_idx+4,2);
            $decode .= substr($payload,$byte_idx+2,2);
            $decode .= substr($payload,$byte_idx,2);
            $byte_idx += 8;
            
            # Status
            my $status = substr($payload,$byte_idx,2);
            $byte_idx += 2;
            
            if ($status eq "00") {
                $decode .= "   ok";
            } else {
                $decode .= "\n".$indent." ".$red_oops.($status_code{$status} || "???");
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6902") {
            # RADAR_RX_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Session ID
            $decode .= "   Session ID:0x";
            $decode .= substr($payload,$byte_idx+6,2);
            $decode .= substr($payload,$byte_idx+4,2);
            $decode .= substr($payload,$byte_idx+2,2);
            $decode .= substr($payload,$byte_idx,2);
            $byte_idx += 8;
            
            # Status
            my $status = substr($payload,$byte_idx,2);
            $byte_idx += 2;
            
            if ($status ne "00") {
                $decode .= "\n".$indent." ".$red_oops.($status_code{$status} || "???");
            } else {
                $decode .= "\n".$indent.$brown;
                
                # Radar Data Type
                my $type = substr($payload,$byte_idx,2);
                $byte_idx += 2;
                
                $decode .= " ".($radar_data_type{$type} || "???");
                
                if ($type eq "00") {
                    # CIR samples
                    $decode .= "\n".$indent.$brown;
                    $decode .= "   "."TAP, TAP, TAP...";
                }
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "2E00") {
            # CORE_DEVICE_INIT_CMD
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Version
            my $major_ver = substr($payload,$byte_idx,2);
            my $minor_ver = substr($payload,$byte_idx+2,2);
            
            $decode .= "   ".($variant{$major_ver.$minor_ver} || "Ver:".$major_ver.".".$minor_ver);
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6E01") {
            # SE_DO_BIND_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            $decode .= "\n".$indent.$brown;
            
            # Status
            $decode .= " ".($status_code{substr($payload,$byte_idx,2)} || "???");
            $byte_idx += 2;
            
            # Count
            $decode .= "   Remaining binding:".hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            # Binding state
            $decode .= "   State:".($binding_state{substr($payload,$byte_idx,2)} || "???");
            $byte_idx += 2;
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6E02") {
            # DBG_DATA_LOGGER_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Session ID
            #$decode .= "   Session ID:0x";
            #$decode .= substr($payload,$byte_idx+6,2);
            #$decode .= substr($payload,$byte_idx+4,2);
            #$decode .= substr($payload,$byte_idx+2,2);
            #$decode .= substr($payload,$byte_idx,2);
            #$byte_idx += 8;
            
            $decode .= "\n".$indent.$brown;
            
            my $data_logger_size = length($payload);
            
            # Calculate space for indent and short address and labels
            my $busy_space = length($indent)+13;
                
            # Truncate the data if exceeds the size of terminal width
            my $data = ($data_logger_size > ($MAX_LINE_SIZE-$busy_space)) ? substr($payload,$byte_idx,$MAX_LINE_SIZE-$busy_space-3)."..." : substr($payload,$byte_idx,$data_logger_size);
            
            $decode .= " Data Logger:".$data;
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6E04") {
            # DBG_CIR0_LOG_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Session ID
            $decode .= "   Session ID:0x";
            $decode .= substr($payload,$byte_idx+6,2);
            $decode .= substr($payload,$byte_idx+4,2);
            $decode .= substr($payload,$byte_idx+2,2);
            $decode .= substr($payload,$byte_idx,2);
            $byte_idx += 8;
            
            $decode .= "\n".$indent.$brown;
            
            my $cir0_log_size = length($payload)-8;
            
            # Calculate space for indent and short address and labels
            my $busy_space = length($indent)+10;
                
            # Truncate the data if exceeds the size of terminal width
            my $data = ($cir0_log_size > ($MAX_LINE_SIZE-$busy_space)) ? substr($payload,$byte_idx,$MAX_LINE_SIZE-$busy_space-3)."..." : substr($payload,$byte_idx,$cir0_log_size);
            
            $decode .= " CIR0 Log:".$data;
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6E05") {
            # DBG_CIR1_LOG_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Session ID
            $decode .= "   Session ID:0x";
            $decode .= substr($payload,$byte_idx+6,2);
            $decode .= substr($payload,$byte_idx+4,2);
            $decode .= substr($payload,$byte_idx+2,2);
            $decode .= substr($payload,$byte_idx,2);
            $byte_idx += 8;
            
            $decode .= "\n".$indent.$brown;
            
            my $cir1_log_size = length($payload)-8;
            
            # Calculate space for indent and short address and labels
            my $busy_space = length($indent)+10;
                
            # Truncate the data if exceeds the size of terminal width
            my $data = ($cir1_log_size > ($MAX_LINE_SIZE-$busy_space)) ? substr($payload,$byte_idx,$MAX_LINE_SIZE-$busy_space-3)."..." : substr($payload,$byte_idx,$cir1_log_size);
            
            $decode .= " CIR1 Log:".$data;
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "4E06") {
            # DBG_GET_ERROR_LOG_RSP
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Add name of OID to store in DBG
            $decode .= "DBG_GET_ERROR_LOG_RSP";
            
            $decode .= "\n".$indent.$brown;
            
            # Exception Type
            my $exception = substr($payload,$byte_idx,2);
            $byte_idx += 8;
            
            $decode .= " Exception:".($exception_type{$exception} || "???");
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "2E07") {
            # DBG_REG_READ_CMD
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Register Address
            $decode .= "   Addr:0x";
            $decode .= substr($payload,$byte_idx+6,2);
            $decode .= substr($payload,$byte_idx+4,2);
            $decode .= substr($payload,$byte_idx+2,2);
            $decode .= substr($payload,$byte_idx,2);
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "4E07") {
            # DBG_REG_READ_RSP
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Add name of OID to store in DBG
            $decode .= "DBG_REG_READ_RSP";
            
            $decode .= "\n".$indent.$brown;
            
            # Register Value
            $decode .= " Register value:0x";
            $decode .= substr($payload,$byte_idx+6,2);
            $decode .= substr($payload,$byte_idx+4,2);
            $decode .= substr($payload,$byte_idx+2,2);
            $decode .= substr($payload,$byte_idx,2);
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "2E08") {
            # DBG_REG_WRITE_CMD
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Register Address
            $decode .= "   Addr:0x";
            $decode .= substr($payload,$byte_idx+6,2);
            $decode .= substr($payload,$byte_idx+4,2);
            $decode .= substr($payload,$byte_idx+2,2);
            $decode .= substr($payload,$byte_idx,2);
            $byte_idx += 8;
            
            # Register Address
            $decode .= "   Value:0x";
            $decode .= substr($payload,$byte_idx+6,2);
            $decode .= substr($payload,$byte_idx+4,2);
            $decode .= substr($payload,$byte_idx+2,2);
            $decode .= substr($payload,$byte_idx,2);
            $byte_idx += 8;
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "4E08") {
            # DBG_REG_WRITE_RSP
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Add name of OID to store in DBG
            $decode .= "DBG_REG_WRITE_RSP";
            
            # Status
            if (substr($payload,$byte_idx,2) ne "00") {
                $decode .= "   ".$red_oops.($status_code{substr($payload,$byte_idx,2)} || "???");
            }
                        
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6E09") {
            # DBG_PSDU_LOG_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Session ID
            $decode .= "   Session ID:0x";
            $decode .= substr($payload,$byte_idx+6,2);
            $decode .= substr($payload,$byte_idx+4,2);
            $decode .= substr($payload,$byte_idx+2,2);
            $decode .= substr($payload,$byte_idx,2);
            $byte_idx += 8;
            
            # Slot Index
            $decode .= "   Slot Idx:".hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            $decode .= "\n".$indent.$brown;
            my $psdu_length = hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            # Calculate space for indent and short address and labels
            my $busy_space = length($indent)+6;
            
            # Truncate the data if exceeds the size of terminal width
            my $data = (($psdu_length*2) > ($MAX_LINE_SIZE-$busy_space)) ? substr($payload,$byte_idx,$MAX_LINE_SIZE-$busy_space-3)."..." : substr($payload,$byte_idx,$psdu_length*2);
            
            $decode .= " PSDU:".$data;
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "4E0A") {
            # SE_GET_BINDING_COUNT_RSP
            
            # Put Byte index after Status
            my $byte_idx = 2;
            
            $decode .= "\n".$indent.$brown;
            
            # Binding available
            $decode .= " ".($binding_available{substr($payload,$byte_idx,2)} || "???");
            $byte_idx += 2;
            
            # SN100 Count
            $decode .= "   SR100 remaining binding:".hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            # SE Count
            $decode .= "   SE remaining binding:".hex(substr($payload,$byte_idx,2));
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6E0B") {
            # DBG_RFRAME_LOG_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Session ID
            my $session_id = substr($payload,$byte_idx+6,2);
            $session_id .= substr($payload,$byte_idx+4,2);
            $session_id .= substr($payload,$byte_idx+2,2);
            $session_id .= substr($payload,$byte_idx,2);
            $byte_idx += 8;
            
            $decode .= "   Session ID:0x".$session_id;
            
            # Number of measurements
            my $nb_meas = hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            $csv_rframe = "";
            
            foreach (1..$nb_meas) {
                $decode .= "\n".$indent.$brown;
                
                if ($device_msg ne "") {
                    $csv_rframe .= $device_msg.";";
                }
                
                $csv_rframe .= "0x".$session_id;
                
                # Mapping
                my $rframe_rx = ((hex(substr($payload,$byte_idx,2)) & 0x80) ? "RX2" : "RX1");
                my $rframe_slot_idx = hex(substr($payload,$byte_idx,2)) & 0x7F;
                $byte_idx += 2;
                
                $csv_rframe .= ";".$rframe_rx;
                $csv_rframe .= ";".$rframe_slot_idx;
                
                $decode .= " ".$rframe_rx." slot idx:".$rframe_slot_idx;
                
                # Status
                my $status = substr($payload,$byte_idx,2);
                $byte_idx += 2;
                
                $csv_rframe .= ";0x".$status;
                
                $decode .= "   Status:".($rframe_dec_status{$status} || "???");
                
                # Line of Sight
                my $nlos = substr($payload,$byte_idx,2);
                $byte_idx += 2;
                
                $csv_rframe .= ";0x".$nlos;
                
                $decode .= "   ".($los_type{$nlos} || "???");
                
                $decode .= "\n".$indent.$brown;
                
                # First path index (unsigned Q10.6 format)
                my $first_path_index = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                $first_path_index = $first_path_index/64;
                $byte_idx += 4;
                
                $csv_rframe .= ";".$first_path_index;
                
                $decode .= "   First path:".$first_path_index."ns";
                
                # Main path index (unsigned Q10.6 format)
                my $main_path_index = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                $main_path_index = $main_path_index/64;
                $byte_idx += 4;
                
                $csv_rframe .= ";".$main_path_index;
                
                $decode .= "   Main path:".$main_path_index."ns";
                
                # SNR main and first paths
                my $snr_main = hex(substr($payload,$byte_idx,2));
                my $snr_first = hex(substr($payload,$byte_idx+2,2));
                $byte_idx += 4;
                
                $csv_rframe .= ";".$snr_main.";".$snr_first;
                
                $decode .= "\n".$indent.$brown;
                
                $decode .= "   SNR main path:".$snr_main."dB";
                $decode .= "   SNR first path:".$snr_first."dB";
                
                # SNR Total (unsigned Q8.8 format)
                my $snr_total = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                $snr_total = $snr_total/256;
                $byte_idx += 4;
                
                $csv_rframe .= ";".$snr_total;
                
                $decode .= "   SNR total:".$snr_total."dB";
                
                # RSSI (signed Q8.8 format)
                my $rssi = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                $rssi -= 0x10000 if ($rssi > 32767);
                $rssi = $rssi/256;
                $byte_idx += 4;
                
                $csv_rframe .= ";".$rssi;
                
                $decode .= "   RSSI:".$rssi."dB";
                
                $decode .= "\n".$indent.$brown;
                
                # CIR main power
                my $cir_main_power = hex(substr($payload,$byte_idx+6,2));
                $cir_main_power = (256*$cir_main_power)+hex(substr($payload,$byte_idx+4,2));
                $cir_main_power = (256*$cir_main_power)+hex(substr($payload,$byte_idx+2,2));
                $cir_main_power = (256*$cir_main_power)+hex(substr($payload,$byte_idx,2));
                $byte_idx += 8;
                
                $csv_rframe .= ";".$cir_main_power;
                
                $decode .= "   CIR main power:".$cir_main_power;
                
                # CIR first path power
                my $cir_first_power = hex(substr($payload,$byte_idx+6,2));
                $cir_first_power = (256*$cir_first_power)+hex(substr($payload,$byte_idx+4,2));
                $cir_first_power = (256*$cir_first_power)+hex(substr($payload,$byte_idx+2,2));
                $cir_first_power = (256*$cir_first_power)+hex(substr($payload,$byte_idx,2));
                $byte_idx += 8;
                
                $csv_rframe .= ";".$cir_first_power;
                
                $decode .= "   CIR first path power:".$cir_first_power;
                
                # Noise variance
                my $noise_variance = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                $byte_idx += 4;
                
                $csv_rframe .= ";".$noise_variance;
                
                $decode .= "   Noise variance:".$noise_variance;
                
                $decode .= "\n".$indent.$brown;
                
                # CFO (signed 16-bits integer)
                my $cfo = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                $cfo -= 0x10000 if ($cfo > 32767);
                $byte_idx += 4;
                
                $csv_rframe .= ";".$cfo;
                
                $decode .= "   CFO:".$cfo;
                
                # AoA Phase (signed Q9.7 value)
                my $aoa_phase = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                $aoa_phase -= 0x10000 if ($aoa_phase > 32767);
                $aoa_phase = $aoa_phase/128;
                $byte_idx += 4;
                
                $csv_rframe .= ";".$aoa_phase;
                
                $decode .= "   AoA Phase:".$aoa_phase."deg";
                
                $decode .= "\n".$indent.$brown."   CIR samples:";
                
                # CIR samples (signed 16-bits complex)
                foreach my $cir_idx (1..16) {
                    my $cir_real = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
                    my $cir_imaginary = (256*hex(substr($payload,$byte_idx+6,2)))+hex(substr($payload,$byte_idx+4,2));
                    $cir_real -= 0x10000 if ($cir_real > 32767);
                    $cir_imaginary -= 0x10000 if ($cir_imaginary > 32767);
                    $byte_idx += 8;
                    
                    my $cir_sample = sprintf("%+06d",$cir_real).sprintf("%+06d",$cir_imaginary)."i";
                    
                    $csv_rframe .= ";".$cir_sample;
                    
                    $decode .= $cir_sample;
                    
                    if (($cir_idx == 5) || ($cir_idx == 11)) {
                        $decode .= "\n".$indent.$brown."     ";
                    } else {
                        $decode .= "   ";
                    }
                }
                
                $csv_rframe .= "\n";
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "4E0C") {
            # SE_GET_BINDING_STATUS_RSP
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Binding status
            $decode .= "   ".($binding_status{substr($payload,$byte_idx,2)} || "???");
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6E0C") {
            # SE_GET_BINDING_STATUS_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            $decode .= "\n".$indent.$brown;
            
            # Binding state
            $decode .= " State:".($binding_state{substr($payload,$byte_idx,2)} || "???");
            $byte_idx += 2;
            
            # SE binding count
            $decode .= "   Remaining binding in SE:".hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            # SR100 binding count
            $decode .= "   Remaining binding in SR100:".hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "2E0D") {
            # SE_DO_TEST_LOOP_CMD
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            $decode .= "\n".$indent.$brown;
            
            # Number of tests
            my $nb_tests = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            $decode .= " Number of tests:".$nb_tests;
            
            # Interval
            my $interval = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            $decode .= "   Interval between two runs:".$interval."ms";
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "4E0D") {
            # SE_DO_TEST_LOOP_RSP
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Test status
            $decode .= "   ".($se_test_loop_status{substr($payload,$byte_idx,2)} || "???");
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6E0D") {
            # SE_DO_TEST_LOOP_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            $decode .= "\n".$indent.$brown;
            
            # Test status
            $decode .= " ".($se_test_loop_result{substr($payload,$byte_idx,2)} || "???");
            $byte_idx += 2;
            
            # Loop count
            my $loop_count = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            $decode .= " Number of loops:".$loop_count;
            
            # Loop pass count
            my $pass_count = (256*hex(substr($payload,$byte_idx+2,2)))+hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            $decode .= " Number of pass:".$pass_count;
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6E0E") {
            # SE_DO_TEST_CONNECTIVITY_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Test status
            $decode .= "   ".($se_test_connectivity_status{substr($payload,$byte_idx,2)} || "???");
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "4E0F") {
            # GET_ALL_UWB_SESSIONS_RSP
            
            # Put Byte index after Status
            my $byte_idx = 2;
            
            # Number of sessions
            my $nb_sessions = hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            foreach (1..$nb_sessions) {
                $decode .= "\n".$indent.$brown;
                
                # Session ID
                $decode .= " Session ID:0x";
                $decode .= substr($payload,$byte_idx+6,2);
                $decode .= substr($payload,$byte_idx+4,2);
                $decode .= substr($payload,$byte_idx+2,2);
                $decode .= substr($payload,$byte_idx,2);
                $byte_idx += 8;
                
                # Session type
                $decode .= "   Type:".($session_type{substr($payload,$byte_idx,2)} || "???");
                $byte_idx += 2;
                
                # Session state
                $decode .= "   ".($session_state{substr($payload,$byte_idx,2)} || "???");
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6E10") {
            # SE_COMM_ERROR_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Status
            my $status = substr($payload,$byte_idx,2);
            $byte_idx += 2;
                
            $decode .= "   ".$red_oops.($status_code{$status} || "???");
            $byte_idx += 2;
            
            if ($status eq "74") {
                $decode .= "\n".$indent.$red;
                            
                $decode .= " CLA:".substr($payload,$byte_idx,2);
                $byte_idx += 2;
                
                $decode .= "   INS:".substr($payload,$byte_idx,2);
                $byte_idx += 2;
                
                $decode .= "   SW:".substr($payload,$byte_idx,4);
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "2E11") {
            # SET_CALIBRATION_CMD
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            $decode .= "\n".$indent.$brown;
            
            # Channel ID
            $decode .= " Channel:".substr($payload,$byte_idx,2);
            $byte_idx += 2;
            
            # Calibration parameter
            $decode .= "   Calibration:".($set_calibration_param{substr($payload,$byte_idx,2)} || "???");
            $byte_idx += 2;
            
            # Calibration value
            my $value_size = length($payload)-4;
            $decode .= "   Value:".substr($payload,$byte_idx,$value_size);
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "4E12") {
            # GET_CALIBRATION_RSP
            
            # Put Byte index after Status
            my $byte_idx = 2;
            
            $decode .= "\n".$indent.$brown;
            
            # Calibration state
            $decode .= " Calibration state:".($calibration_state{substr($payload,$byte_idx,2)} || "???");
            $byte_idx += 2;
            
            # Calibration value
            my $value_size = length($payload)-4;
            $decode .= "   Value:".substr($payload,$byte_idx,$value_size);
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6E13") {
            # BINDING_STATUS_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Binding state
            $decode .= "   State:".($binding_state{substr($payload,$byte_idx,2)} || "???");
            $byte_idx += 2;
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6E14") {
            # SCHEDULER_STATUS_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Number of sessions
            my $nb_sessions = hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            foreach (1..$nb_sessions) {
                $decode .= "\n".$indent.$brown;
                
                # Session ID
                $decode .= " Session ID:0x";
                $decode .= substr($payload,$byte_idx+6,2);
                $decode .= substr($payload,$byte_idx+4,2);
                $decode .= substr($payload,$byte_idx+2,2);
                $decode .= substr($payload,$byte_idx,2);
                $byte_idx += 8;
                
                # Scheduler Status
                $decode .= "   Status:".($scheduler_status{substr($payload,$byte_idx,2)} || "???");
                $byte_idx += 2;
                
                # Successful scheduling
                my $success_sch = hex(substr($payload,$byte_idx+6,2));
                $success_sch = (256*$success_sch)+hex(substr($payload,$byte_idx+4,2));
                $success_sch = (256*$success_sch)+hex(substr($payload,$byte_idx+2,2));
                $success_sch = (256*$success_sch)+hex(substr($payload,$byte_idx,2));
                $byte_idx += 8;
                
                $decode .= "   Success:".$success_sch;
                
                # Unsuccessful scheduling
                my $unsuccess_sch = hex(substr($payload,$byte_idx+6,2));
                $unsuccess_sch = (256*$unsuccess_sch)+hex(substr($payload,$byte_idx+4,2));
                $unsuccess_sch = (256*$unsuccess_sch)+hex(substr($payload,$byte_idx+2,2));
                $unsuccess_sch = (256*$unsuccess_sch)+hex(substr($payload,$byte_idx,2));
                $byte_idx += 8;
                
                $decode .= "   Unsuccess:".$unsuccess_sch;
                
                # Priority
                $decode .= "   Priority:".hex(substr($payload,$byte_idx,2));
                $byte_idx += 2;
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6E15") {
            # UWB_SESSION_KDF_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            $decode .= "\n".$indent.$brown;
            my $line_length = length($indent);
            
            # Number of parameters
            my $nb_params = hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            foreach (1..$nb_params) {
                my $param_id = substr($payload,$byte_idx,2);
                $byte_idx += 2;
                
                # UCI Test Configuration parameter
                $param_id = $kdf_param{$param_id} || "?".$param_id."?";
                
                my $param_length = hex(substr($payload,$byte_idx,2));
                $byte_idx += 2;
                
                # Calculate length for indent, space, param id and colon
                my $busy_space = length($indent)+length($param_id)+2;
                
                # Truncate the value if exceeds the size of terminal width
                my $value = (($param_length*2) > ($MAX_LINE_SIZE-$busy_space)) ? substr($payload,$byte_idx,$MAX_LINE_SIZE-$busy_space-3)."..." : substr($payload,$byte_idx,$param_length*2);
                $byte_idx += $param_length*2;
                
                # Check if decoding exceeds the size of terminal width
                $line_length += length($param_id)+length($value)+4;
                
                if ($line_length > $MAX_LINE_SIZE) {
                    # Add new line
                    $decode .= "\n".$indent;
                    $line_length = length($indent)+length($param_id)+length($value)+2;
                }
                
                $decode .= " ".$param_id.":".$value."  ";
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6E16") {
            # UWB_WIFI_COEX_IND_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            $decode .= "\n".$indent.$brown;
            
            # WIFI Co-existence Status
            $decode .= " Status:".($wifi_coex_status{substr($payload,$byte_idx,2)} || "???");
            $byte_idx += 2;
            
            # Slot index
            my $slot_index = hex(substr($payload,$byte_idx+6,2));
            $slot_index = (256*$slot_index)+hex(substr($payload,$byte_idx+4,2));
            $slot_index = (256*$slot_index)+hex(substr($payload,$byte_idx+2,2));
            $slot_index = (256*$slot_index)+hex(substr($payload,$byte_idx,2));
            $byte_idx += 8;
            
            $decode .= "   Slot Index:".$slot_index;
            
            # Session ID
            $decode .= "   Session ID:0x";
            $decode .= substr($payload,$byte_idx+6,2);
            $decode .= substr($payload,$byte_idx+4,2);
            $decode .= substr($payload,$byte_idx+2,2);
            $decode .= substr($payload,$byte_idx,2);
            $byte_idx += 8;
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6E17") {
            # WLAN_UWB_IND_ERR_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            $decode .= "\n".$indent.$brown;
            
            # WLAN UWB IND Status
            $decode .= " Status:".($wlan_uwb_ind_status{substr($payload,$byte_idx,2)} || "???");
            $byte_idx += 2;
            
            # Slot index
            my $slot_index = hex(substr($payload,$byte_idx+6,2));
            $slot_index = (256*$slot_index)+hex(substr($payload,$byte_idx+4,2));
            $slot_index = (256*$slot_index)+hex(substr($payload,$byte_idx+2,2));
            $slot_index = (256*$slot_index)+hex(substr($payload,$byte_idx,2));
            $byte_idx += 8;
            
            $decode .= "   Slot Index:".$slot_index;
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "2E18") {
            # DO_CALIBRATION_CMD
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            $decode .= "\n".$indent.$brown;
            
            # Channel ID
            $decode .= " Channel:".substr($payload,$byte_idx,2);
            $byte_idx += 2;
            
            # Calibration parameter
            $decode .= "   Calibration:".($do_calibration_param{substr($payload,$byte_idx,2)} || "???");
            $byte_idx += 2;
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6E18") {
            # DO_CALIBRATION_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Status
            $decode .= "   ".($status_code{substr($payload,$byte_idx,2)} || "???");
            $byte_idx += 2;
            
            $decode .= "\n".$indent.$brown;
            
            # Value
            my $value_size = length($payload)-2;
            
            # Calculate space for indent and short address and labels
            my $busy_space = length($indent)+7;
            
            # Truncate the data if exceeds the size of terminal width
            my $data = ($value_size > ($MAX_LINE_SIZE-$busy_space)) ? substr($payload,$byte_idx,$MAX_LINE_SIZE-$busy_space-3)."..." : substr($payload,$byte_idx,$value_size);
            
            $decode .= " Value:".$data;
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "4E19") {
            # QUERY_TEMPERATURE_RSP
            
            # Put Byte index after Status
            my $byte_idx = 2;
            
            # Temperature
            $decode .= "   ".hex(substr($payload,$byte_idx,2))." Celsius";
            $byte_idx += 2;
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6E1A") {
            # SE_COMM_DATA_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            $decode .= "\n".$indent.$brown;
            
            # C_APDU length
            my $c_apdu_length = hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            # C_APDU data
            my $c_apdu_data = substr($payload,$byte_idx,2*$c_apdu_length);
            $byte_idx += 2*$c_apdu_length;
            
            $decode .= " C-APDU:".$c_apdu_data;
            
            $decode .= "\n".$indent.$brown;
            
            # R_APDU length
            my $r_apdu_length = hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            # R_APDU data
            my $r_apdu_data = substr($payload,$byte_idx,2*$r_apdu_length);
            $byte_idx += 2*$r_apdu_length;
            
            $decode .= " R-APDU:".$r_apdu_data;
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "2E1B") {
            # UWB_WLAN_UART_CONNECTIVITY_TEST_CMD
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            $decode .= "\n".$indent.$brown;
            
            # UART Payload length
            my $uart_payload_length = hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            # UART Payload length
            my $uart_payload_data = substr($payload,$byte_idx,2*$uart_payload_length);
            $byte_idx += 2*$uart_payload_length;
            
            $decode .= " UART Payload:".$uart_payload_data;
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6E1B") {
            # UWB_WLAN_UART_CONNECTIVITY_TEST_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Status
            my $status = substr($payload,$byte_idx,2);
            $byte_idx += 2;
                
            if ($status eq "00") {
                $decode .= "\n".$indent.$brown;
            
                # UART Payload length
                my $uart_payload_length = hex(substr($payload,$byte_idx,2));
                $byte_idx += 2;
                
                # UART Payload length
                my $uart_payload_data = substr($payload,$byte_idx,2*$uart_payload_length);
                $byte_idx += 2*$uart_payload_length;
                
                $decode .= " UART Payload:".$uart_payload_data;
            } else {
                $decode .= "   ".$red_oops.($status_code{$status} || "???");
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "2E1C") {
            # GENERATE_TAG_CMD
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            $decode .= "\n".$indent.$brown;
            
            $decode .= " Key:".substr($payload,$byte_idx,16);
            $byte_idx += 16;
            
            $decode .= "   Tag option:".($tag_option{substr($payload,$byte_idx,2)} || "???");
            $byte_idx += 2;
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6E1C") {
            # GENERATE_TAG_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Status
            my $status = substr($payload,$byte_idx,2);
            $byte_idx += 2;
                
            if ($status eq "00") {
                $decode .= "\n".$indent.$brown;
            
                # CMAC Tag
                $decode .= " CMAC Tag:".substr($payload,$byte_idx,32);
                $byte_idx += 32;
            } else {
                $decode .= "   ".$red_oops.($status_code{$status} || "???");
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "2E1D") {
            # VERIFY_CALIB_DATA_CMD
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            $decode .= "\n".$indent.$brown;
            
            # Key
            $decode .= " Key:".substr($payload,$byte_idx,16);
            $byte_idx += 16;
            
            #CMAC Tag
            $decode .= "   CMAC Tag::".substr($payload,$byte_idx,32);
            $byte_idx += 32;
            
            $decode .= "\n".$indent.$brown;
            
            $decode .= " Tag option:".($tag_option{substr($payload,$byte_idx,2)} || "???");
            $byte_idx += 2;
            
            $decode .= "   Tag version:".substr($payload,$byte_idx,4);
            $byte_idx += 4;
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6E1D") {
            # VERIFY_CALIB_DATA_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Status
            $decode .= "   ".($status_code{substr($payload,$byte_idx,2)} || "???");
            $byte_idx += 2;
                
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "2E1E") {
            # CONFIGURE_AUTH_TAG_OPTIONS_CMD
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            $decode .= "\n".$indent.$brown;
            
            # Device Specific tag option
            $decode .= " Device Specific tag option:".substr($payload,$byte_idx,2);
            $byte_idx += 2;
            
            $decode .= "\n".$indent.$brown;
            
            # Model Specific tag option
            $decode .= " Model Specific tag option:".substr($payload,$byte_idx,2);
            $byte_idx += 2;
            
            $decode .= "\n".$indent.$brown;
            
            # Label
            $decode .= " Label:".substr($payload,$byte_idx,4);
            $byte_idx += 4;
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6E1E") {
            # CONFIGURE_AUTH_TAG_OPTIONS_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Status
            $decode .= "   ".($status_code{substr($payload,$byte_idx,2)} || "???");
            $byte_idx += 2;
                
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "2E1F") {
            # CONFIGURE_AUTH_TAG_VERSION_CMD
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Tag version
            $decode .= "   ".substr($payload,$byte_idx,4);
            $byte_idx += 4;
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "2E20") {
            # CALIBRATION_INTEGRITY_PROCTECTION_CMD
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            $decode .= "\n".$indent.$brown;
            
            # Tag option
            $decode .= " ".($tag_option{substr($payload,$byte_idx,2)} || "???");
            $byte_idx += 2;
            
            # Calibration Parameters bitmask
            $decode .= "   bitmask:".substr($payload,$byte_idx+2,2).substr($payload,$byte_idx,2);
            $byte_idx += 4;
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "2E21") {
            # GET_INTERFACE_STATUS_CMD
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Interface
            $decode .= "   ".($interface{substr($payload,$byte_idx,2)} || "???");
            $byte_idx += 2;
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "4E21") {
            # GET_INTERFACE_STATUS_RSP
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Interface
            $decode .= "   ".($interface_status{substr($payload,$byte_idx,2)} || "???");
            $byte_idx += 2;
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6E22") {
            # UWB_WLAN_COEX_MAX_ACTIVE_GRANT_DURATION_EXCEEDED_WAR_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Status
            $decode .= "   ".($status_code{substr($payload,$byte_idx,2)} || "???");
            $byte_idx += 2;
                
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "4E23") {
            # QUERY_UWB_TIMESTAMP_RSP
            
            # Put Byte index after Status
            my $byte_idx = 2;
            
            # UWB Timestamp
            my $uwb_ts_s = hex(substr($payload,$byte_idx+6,2));
            $uwb_ts_s = (256*$uwb_ts_s)+hex(substr($payload,$byte_idx+4,2));
            $uwb_ts_s = (256*$uwb_ts_s)+hex(substr($payload,$byte_idx+2,2));
            $uwb_ts_s = (256*$uwb_ts_s)+hex(substr($payload,$byte_idx,2));
            $byte_idx += 8;
            
            my $uwb_ts_us = hex(substr($payload,$byte_idx+6,2));
            $uwb_ts_us = (256*$uwb_ts_us)+hex(substr($payload,$byte_idx+4,2));
            $uwb_ts_us = (256*$uwb_ts_us)+hex(substr($payload,$byte_idx+2,2));
            $uwb_ts_us = (256*$uwb_ts_us)+hex(substr($payload,$byte_idx,2));
            $byte_idx += 8;
            
            $decode .= "   Seconds:".$uwb_ts_s."   Microseconds:".$uwb_ts_us;
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "2E24") {
            # URSK_DELETION_REQ_CMD
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Number of session ID
            my $nb_session_id = hex(substr($payload,$byte_idx,2));
            $byte_idx += 2;
            
            $decode .= "\n".$indent.$brown." Sessions ID:";
            
            foreach (1..$nb_session_id) {
                $decode .= "0x";
                
                # Session ID
                $decode .= substr($payload,$byte_idx+6,2);
                $decode .= substr($payload,$byte_idx+4,2);
                $decode .= substr($payload,$byte_idx+2,2);
                $decode .= substr($payload,$byte_idx,2);
                $byte_idx += 8;
                
                $decode .= "   ";
            }
            
            $decode .= $nocolor;
        }
        
        elsif ($mt_gid_oid eq "6E24") {
            # URSK_DELETION_REQ_NTF
            
            # Put Byte index on the beginning of payload
            my $byte_idx = 0;
            
            # Status
            my $status = substr($payload,$byte_idx,2);
            $byte_idx += 2;
                
            if ($status ne "00") {
                $decode .= "   ".$red_oops.($status_code{$status} || "???");
            } else {
                # Number of session ID
                my $nb_session_id = hex(substr($payload,$byte_idx,2));
                $byte_idx += 2;
                
                foreach (1..$nb_session_id) {
                    $decode .= "\n".$indent.$brown." Session ID:0x";
                    
                    # Session ID
                    $decode .= substr($payload,$byte_idx+6,2);
                    $decode .= substr($payload,$byte_idx+4,2);
                    $decode .= substr($payload,$byte_idx+2,2);
                    $decode .= substr($payload,$byte_idx,2);
                    $byte_idx += 8;
                    
                    $decode .= "   ".($ursk_deletion_status{substr($payload,$byte_idx,2)} || "???");;
                    $byte_idx += 2;
                }
            }
            
            $decode .= $nocolor;
        }
    }
    
    elsif ($mt_gid_oid eq "0000") {
        # Data Packet
        
        if ($pbf == 1) {
            if ($seg_mt_gid_oid ne $mt_gid_oid) {
                $seg_mt_gid_oid = $mt_gid_oid;
                
                # Copy payload in Segment
                $seg_payload = $payload;
            } else {
                # Concatenate payload in Segment
                $seg_payload .= $payload;
            }
            
            $decode .= "   Segment".$nocolor;
            
            # Exit UCI Parser
            return;
        } elsif ($seg_payload ne "") {
            if ($seg_mt_gid_oid eq $mt_gid_oid) {
                # Complete Segment
                $payload = $seg_payload.$payload;
            }
            
            # Clear Segment
            $seg_mt_gid_oid = "";
            $seg_payload = "";
        }
        
        # Put Byte index on the beginning of payload
        my $byte_idx = 0;
        
        $decode .= "\n".$indent.$brown;
        
        # Session ID
        $decode .= " Session ID:0x";
        $decode .= substr($payload,$byte_idx+6,2);
        $decode .= substr($payload,$byte_idx+4,2);
        $decode .= substr($payload,$byte_idx+2,2);
        $decode .= substr($payload,$byte_idx,2);
        $byte_idx += 8;
        
        # MAC Address
        $decode .= "   Addr:0x";
        $decode .= substr($payload,$byte_idx+14,2);
        $decode .= substr($payload,$byte_idx+12,2);
        $decode .= substr($payload,$byte_idx+10,2);
        $decode .= substr($payload,$byte_idx+8,2);
        $decode .= substr($payload,$byte_idx+6,2);
        $decode .= substr($payload,$byte_idx+4,2);
        $decode .= substr($payload,$byte_idx+2,2);
        $decode .= substr($payload,$byte_idx,2);
        $byte_idx += 16;
        
        $decode .= "\n".$indent.$brown;
        
        # Data
        my $data_size = length($payload)-$byte_idx;
        
        # Calculate space for indent and short address and labels
        my $busy_space = length($indent)+6;
            
        # Truncate the data if exceeds the size of terminal width
        my $data = ($data_size > ($MAX_LINE_SIZE-$busy_space)) ? substr($payload,$byte_idx,$MAX_LINE_SIZE-$busy_space-3)."..." : substr($payload,$byte_idx,$data_size);
        
        $decode .= " Data:".$data;
        
        $decode .= $nocolor;
    }
    
    $decode .= $nocolor;
}


sub signal_handler {
    close $fh_input if defined $fh_input;
    close $fh_logcat if defined $fh_logcat;
    close $fh_decode if defined $fh_decode;
    close $fh_rangedata if defined $fh_rangedata;
    close $fh_dbg if defined $fh_dbg;
    
    die $nocolor."Caught interrupt signal\n";
}


#########################################################################################
print $nocolor."usage:
. live decoding              > adb logcat | $this
. with timing                > adb logcat -v time | $this
. with logcat store          > adb logcat | $this -logcat=[file_name]
. with decoded store         > adb logcat | $this -decode=[file_name]
. with range data store      > adb logcat | $this -rangedata=[file_name]
. with rframe data store     > adb logcat | $this -rframe=[file_name]
. with DBG store             > adb logcat | $this -dbg=[file_name]
. with repeated frame filter > adb logcat | $this -norepeat
. with debug traces          > adb logcat | $this -debug
. without stats              > adb logcat | $this -nostat
. with input on STDOUT       > adb logcat | $this -tee
. with specific keyword      > adb logcat | $this keyword
. with Nfc stack             > adb logcat | $this Nfc
. decode a file              > $this -input=[file_name]
Default modules: NxpUciX and NxpUciR
$date_version\n\n";

#
# Check options (file recording; debug)
#
foreach my $request (@ARGV) {
    if ($request =~ /^-input=([\w\-\+\.:\\\/\s]+)/) {
        open($fh_input, "<", $1) or die "(".$!.") Could not open file '".$1."'\n";
        print "input: '".$1."' opened\n\n";
    }
    elsif ($request =~ /^-logcat=([\w\-\+\.]+)/) {
        open($fh_logcat, ">", $1) or die "(".$!.") Could not open file '".$1."'\n";
        print "logcat: '".$1."' opened\n\n";
    }
    elsif ($request =~ /^-decode=([\w\-\+\.]+)/) {
        open($fh_decode, ">", $1) or die "(".$!.") Could not open file '".$1."'\n";
        print "decode: '".$1."' opened\n\n";
    }
    elsif ($request =~ /^-rangedata=([\w\-\+\.]+)/) {
        open($fh_rangedata, ">", $1) or die "(".$!.") Could not open file '".$1."'\n";
        print "rangedata: '".$1."' opened\n\n";
    }
    elsif ($request =~ /^-rframe=([\w\-\+\.]+)/) {
        open($fh_rframe, ">", $1) or die "(".$!.") Could not open file '".$1."'\n";
        print "rframe: '".$1."' opened\n\n";
        $csv_rframe_first = 1;
    }
    elsif ($request =~ /^-dbg=([\w\-\+\.]+)/) {
        open($fh_dbg, ">", $1) or die "(".$!.") Could not open file '".$1."'\n";
        print "dbg: '".$1."' opened\n\n";
    }
    elsif ($request =~ /^-norepeat/) {
        $isNoRepeat = 1;
    }
    elsif ($request =~ /^-debug/) {
        $disp_debug = 1;
    }
    elsif ($request =~ /^-nostat/) {
        $disp_stat = 0;
    }
    elsif ($request =~ /^-tee/) {
        $tee = 1;
    }
    else {
        $patKeywords .= "|" if $patKeywords;
        $patKeywords .= $request;
    }
}

if ($patKeywords) {
    debug_print "patKeywords:".$patKeywords."\n";
} else {
    debug_print "No patKeywords\n";
}

while ($parse_again || ($line = <$fh_input>))
{
    if ($parse_again) {
        $line = $parse_again;    
        $parse_again = "";
    } else {
        # Store line in file
        print $fh_logcat $line if defined $fh_logcat;
    }
    
    debug_print "line:".$line;
    
    # Duplicate input to STDOUT
    print $line if ($tee);
    
    # Exit while is word "exit" or "EXIT"
    # last if /exit/i;
    
    # Skip blank lines
    next if ($line =~ /^\s*$/);
    
    # Skip comment lines
    print $comment_color.$line.$nocolor if ($line =~/^#=>/);
    next if ($line =~ /^#/);
    
    
    # Initialize all variables used for display
    $color = $nocolor;
    $device_msg = "";
    $sens = "";
    $bytes = "";
    $frame = "";
    $msg = "";
    $decode = "";
    $csv_rangedata = "";
    $csv_rframe = "";
    
    # Extract timestamp
    if ($line =~ /(\d{2}:\d{2}:\d{2}\.\d{3})/) {
        $time = $1;
        $indent = $tab_long;
    }
    elsif ($line =~ /\[\w\x20(\d{1,12})\x20\d+\]/) {
        # Extract time from boot
        $time = $1.(" " x (12-length($1)));
        $indent = $tab_long;
    }
    else {
        $time = "";
        $indent = $tab_short;
    }
    
    # Extract partial frame in case of multiple lines block
    if ($multi_line{"mode"}) {
        if (($multi_line{"mode"} eq "Rhodes_RX") && ($line =~ /\[DUT_RX\]\x20{1,3}\d{1,4}\x20:\x20([0-9A-Fa-f\x20]+)/)) {
            # From Rhodes USB log (reception)
            
            # Store payload
            $multi_line{"buffer"} .= $1;
            
            # Force end of concatanation
            $multi_line{"mode"} = "End";
            
            # Go to next line
            next;
        }
        else {
            # End of concatenation
            
            # Store the current lien to parse it again later
            $parse_again = $line;
            
            # Put timestamp, indent and direction from multi_line storage
            $time = $multi_line{"time"};
            $indent = $multi_line{"indent"};
            $sens = $multi_line{"sens"};
            
            # Put buffer into UCI frame, with uppercase
            $frame = uc $multi_line{"buffer"};
            
            # Remove spaces and new line
            $frame =~ s/\s+//g;
            
            # Reset multiple line mode
            $multi_line{"mode"} = "";
        }
    }
    
    if (!(($sens) && ($frame))) {
        # Extract the direction from multiple lines block and start concatenation
        if ($line =~ /\[DUT_RX\]\x20{1,3}\d{1,4}\x20:\x20([0-9A-Fa-f\x20]+)/) {
            # from Rhodes USB log (reception)
            
            $multi_line{"mode"} = "Rhodes_RX";
            
            # Store direction
            $multi_line{"sens"} = $uwbd2dh;
            
            # Store header
            $multi_line{"buffer"} = $1;
            
            # Store timestamp and indent
            $multi_line{"time"} = $time;
            $multi_line{"indent"} = $indent;
        }
        
        # Extract the direction and the UCI frame from the current line
        if ($line =~ /NxpUci([XR]).+len\x20=\x20{1,4}(\d{1,4})\x20{1,4}(?:<|<=|=>|>)\x20([0-9A-Fa-f\x20]+)/) {
            # from 'adb logcat [-v brief | -v tag | -v time | -v threadtime]'
            
            # "X" for transmission and "R" for reception
            $sens = ($1 eq "X") ? $dh2uwbd : $uwbd2dh;
            
            # Store the number of bytes
            #$bytes = $2;
            
            # Store UCI frame with uppercase
            $frame = uc $3;
            
            # Remove spaces and new line
            $frame =~ s/\s+//g;
        }
        elsif ($line =~ /NXPUCI([XR])\x20(?:<=|=>)\x20{1,3}((?:[0-9A-Fa-f][0-9A-Fa-f]\x20{0,2})+)/) {
            # from Python scripts
            
            # "X" for transmission and "R" for reception
            $sens = ($1 eq "X") ? $dh2uwbd : $uwbd2dh;
            
            # Store UCI frame with uppercase
            $frame = uc $2;
            
            # Remove spaces and new line
            $frame =~ s/\s+//g;
        }
        elsif ($line =~ /\[DUT_TX\]\x20{1,3}\d{1,4}\x20:\x20(?:01)\x20(?:00)\x20(?:[0-9A-Fa-f][0-9A-Fa-f])\x20([0-9A-Fa-f\x20]+)/) {
            # from Rhodes USB log (transmission)
            # Skip header 01 00 Len
            
            # Store direction
            $sens = $dh2uwbd;
            
            # Store the UCI frame with uppercase
            $frame = uc $1;
            
            # Remove spaces and new line
            $frame =~ s/\s+//g;
        }
        elsif ($line =~ /TMLUWB\x20\x20:(TX|RX).+\x20:([0-9A-Fa-f\x20]+)/) {
            # from SR150
            
            # "TX" for transmission and "RX" for reception
            $sens = ($1 eq "TX") ? $dh2uwbd : $uwbd2dh;
            
            # Store UCI frame with uppercase
            $frame = uc $2;
            
            # Remove spaces and new line
            $frame =~ s/\s+//g;
        }
        elsif ($line =~ /TMLUWB\x20\x20:(TX|RX).+\[\x20{0,2}(\d{1,3})\]:\x20([0-9A-Fa-f\x20]+)/) {
            # from SR040
            
            # "TX" for transmission and "RX" for reception
            $sens = ($1 eq "TX") ? $dh2uwbd : $uwbd2dh;
            
            # Store the number of bytes
            #$bytes = $2;
            
            # Store UCI frame with uppercase
            $frame = uc $3;
            
            # Remove spaces and new line
            $frame =~ s/\s+//g;
        }
        elsif ($line =~ /\[(MASTER|ANCHOR\d)\]\x20(TX|RX):\x20+((?:[0-9A-Fa-f][0-9A-Fa-f]:{0,1})+)/) {
            # from FW Testbench
            
            # Device of the message
            $device_msg = "[".uc $1."]".(($1 eq "MASTER") ? "  " : " ");
            
            # "TX" for transmission and "RX" for reception
            $sens = ($2 eq "TX") ? $dh2uwbd : $uwbd2dh;
            
            # Store UCI frame with uppercase
            $frame = uc $3;
            
            # Remove colon and new line
            $frame =~ s/:+//g;
        }
        
        # Clear reparsing because current line is just parsed
        $parse_again = "";
    }
    
    # Start decoding
    if ((!$isFwDownload) && ($sens) && ($frame) && ($frame ne $frame_memo)) {
        # Check frame length
        if ($bytes ne "" && length($frame) != (2*$bytes)) {
            imprime $red.$time.$sens."Mismatch in frame length".$nocolor."\n";
        }
        
        if ($frame eq "040000") {
            # SR040 Reset short command
            $decode = "   SR040 Hardreset";
        }
        elsif ($frame eq "01020304") {
            # SR040 Reset short response
            $decode = "";
        } else {
            UciParser();
        }
        
        # Statistics
        if ($decode =~ $oops) {
            push (@oops_stats, $nocolor.$time.":".$decode."\n".$nocolor);
        }
        
        # Highligth lines ended with "///"
        if ($line =~ /\/\/\/$/) {
            $color = $comment_color;
        }
        
        # Display the decoded frame
        imprime $color.$device_msg.$time.$sens.$frame.$msg.$decode.$nocolor."\n";
        
        # Range data store
        if ((defined $fh_rangedata) && ($csv_rangedata ne "")) {
            if ($csv_ranging_type ne $csv_type_memo) {
                if ($csv_ranging_type eq "00") {
                    print $fh_rangedata "Ranging Measurement Type 0x00: One Way Ranging Measurement (TDoA)\n";
                    if ($device_msg ne "") {
                        print $fh_rangedata "Device;";
                    }
                    print $fh_rangedata "Seq Counter;Session ID;RMT;Meas Idx;MAC Addr;Frame Type;NLoS;AoA Azimuth;AoA Azimuth FoM; AoA Elevation;AoA Elevation FoM;Timestamp;Blink Frame Number;Antenna Pair;Authenticity Tag;RSSI RX1; RSSI RX2;PDoA...\n";
                } elsif ($csv_ranging_type eq "01") {
                    print $fh_rangedata "Ranging Measurement Type 0x01: Two Way Ranging Measurement (SS-TWR DS-TWR)\n";
                    if ($device_msg ne "") {
                        print $fh_rangedata "Device;";
                    }
                    print $fh_rangedata "Seq Counter;Session ID;RMT;Meas Idx;MAC Addr;Status;NLoS;Distance;AoA Azimuth;AoA Azimuth FoM; AoA Elevation;AoA Elevation FoM;Dest AoA Azimuth;Dest AoA Azimuth FoM; Dest AoA Elevation;Dest AoA Elevation FoM;Slot Index;Antenna Pair;Authenticity Tag;RSSI RX1; RSSI RX2;Dist 2;PDoA...\n";
                } elsif ($csv_ranging_type eq "02") {
                    print $fh_rangedata "Ranging Measurement Type 0x02: Downlink TDoA Measurement\n";
                    if ($device_msg ne "") {
                        print $fh_rangedata "Device;";
                    }
                    print $fh_rangedata "Seq Counter;Session ID;RMT;Meas Idx;Msg Type;MAC Addr;Status;Block Idx;Round Idx;NLoS;TX Timestamp, RX Timestamp;CFO Anchor;CFO;Reply Time Initiator;Reply Time Responder;VS...\n";
                } else {
                    print $fh_rangedata "Unknown Ranging Measurement Type\n";
                }
                
                $csv_type_memo = $csv_ranging_type;
            }
            
            print $fh_rangedata $csv_rangedata;
        }
        
        # Rframe data store
        if ((defined $fh_rframe) && ($csv_rframe ne "")) {
            if ($csv_rframe_first > 0) {
                if ($device_msg ne "") {
                    print $fh_rframe "Device;";
                }
                print $fh_rframe "Session ID;RX;Slot Index;Status;NLoS;First Path Index;Main Path Index;SNR Main Path;SNR First Path;SNR Total;RSSI;CIR Main Power;CIR First Path Power;Noise Variance;CFO;AoA Phase;CIR samples\n";
                $csv_rframe_first = 0;
            }
            print $fh_rframe $csv_rframe;
        }
        
        # DBG store
        if ((defined $fh_dbg) && ($msg =~ /DBG_/)) {
            dbg_store $color.$time.$sens.$frame.$msg.$decode.$nocolor."\n";
        }
        
        # Store last parse frame
        $frame_memo = ($isNoRepeat ? $frame : "");
    }
    
    # FW Download mode
    if (($isFwDownload) && ($sens) && ($frame) && ($frame ne $frame_memo)) {
        # Display the frame without any decoding
        imprime $nocolor.$time.$sens.$frame.$nocolor."\n";
    }
    
    
    # Check if the current line contains MW or FW information
    if ($line =~ /$patMWVersion/) {
        # MW Version
        imprime $yellow.$1.$nocolor."\n";
    }
    elsif ($line =~ /$patFWDownload/) {
        # Start FW Download
        $isFwDownload = 1;
        imprime $grey.$time."   Start FW download".$nocolor."\n";
    }
    elsif ($line =~ /$patHIFImage/) {
        # HIF Image
        imprime $grey.$time."   HIF Image ".$1.$nocolor."\n";
        
        if ($1 =~ /Transfer Complete/) {
            $isFwDownload = 0;
        }
    }
    
    # Check if the current line contains one of the word in argument list
    if ($patKeywords && $line =~ /$patKeywords/) {
        # Remove newline
        chomp($frame = $line);
        
        # Truncate line if exceed the width of the terminal
        if (length($frame) > $MAX_LINE_SIZE) {
            $frame = substr($frame, 0, $MAX_LINE_SIZE)."...";
        }
        
        imprime $nocolor.$frame.$nocolor."\n";
    }
}

close $fh_input if defined $fh_input;
close $fh_logcat if defined $fh_logcat;

if ($disp_stat) {
    imprime $white."\n----------------------------------\n\nOverall stats:\n--------------".$nocolor."\n";
    if (scalar @oops_stats > 0) {
        imprime $white."\n* Errors: ".scalar @oops_stats.$nocolor."\n";
        imprime @oops_stats;
    }
}

imprime $nocolor."\n\n";

close $fh_decode if defined $fh_decode;
close $fh_rangedata if defined $fh_rangedata;
close $fh_dbg if defined $fh_dbg;
