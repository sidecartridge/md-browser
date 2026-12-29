#ifndef MBEDTLS_CONFIG_TLS_CLIENT_H
#define MBEDTLS_CONFIG_TLS_CLIENT_H

/* Workaround for some mbedtls source files using INT_MAX without including
 * limits.h */
#include <limits.h>

#define MBEDTLS_NO_PLATFORM_ENTROPY
#define MBEDTLS_ENTROPY_HARDWARE_ALT

// Asymmetric TLS record buffers. The IN buffer MUST be the full 16KB: TLS
// peers send records up to 16KB (real servers do for both certificate
// chains and data), and mbedTLS cannot receive a record larger than this
// buffer — with 4KB the handshake died on real certificate chains and
// data transfer hung on 16KB records (hardware-observed). The OUT buffer
// stays small: our requests are tiny. Costs ~16KB heap per TLS session;
// one download session runs at a time.
#define MBEDTLS_SSL_RENEGOTIATION 0
#define MBEDTLS_SSL_IN_CONTENT_LEN 16384
#define MBEDTLS_SSL_OUT_CONTENT_LEN 4096

#define MBEDTLS_ALLOW_PRIVATE_ACCESS
// MBEDTLS_HAVE_TIME is required to compile the SDK's altcp_tls_mbedtls.c
// (mbedtls_ssl_session.start only exists with it). Millisecond time comes
// from mbedtls_ms_time.c (time since boot). There is still NO wall-clock
// time source: MBEDTLS_HAVE_TIME_DATE stays off, so certificate validity
// periods cannot be checked (constraint C-02).
#define MBEDTLS_HAVE_TIME
#define MBEDTLS_PLATFORM_C
// The app provides mbedtls_ms_time() (mbedtls_ms_time.c, ms since boot)
#define MBEDTLS_PLATFORM_MS_TIME_ALT

// Symmetric ciphers
#define MBEDTLS_CIPHER_MODE_CBC       // Cipher block chaining
#define MBEDTLS_CIPHER_MODE_CFB       // Cipher feedback mode
#define MBEDTLS_CIPHER_MODE_CTR       // Counter block cipher mode
#define MBEDTLS_CIPHER_MODE_OFB       // Output feedback mode
#define MBEDTLS_CIPHER_MODE_XTS       // XOR-encrypt-XOR
#define MBEDTLS_CIPHER_PADDING_PKCS7  // Padding modes
#define MBEDTLS_CIPHER_PADDING_ONE_AND_ZEROS
#define MBEDTLS_CIPHER_PADDING_ZEROS_AND_LEN
#define MBEDTLS_CIPHER_PADDING_ZEROS

// Weak cipher suite removal
#define MBEDTLS_REMOVE_ARC4_CIPHERSUITES  // ARC4
#define MBEDTLS_REMOVE_3DES_CIPHERSUITES  // 3DES

// Elliptic curves
#define MBEDTLS_ECP_DP_SECP192R1_ENABLED
#define MBEDTLS_ECP_DP_SECP224R1_ENABLED
#define MBEDTLS_ECP_DP_SECP256R1_ENABLED
#define MBEDTLS_ECP_DP_SECP384R1_ENABLED
#define MBEDTLS_ECP_DP_SECP521R1_ENABLED
#define MBEDTLS_ECP_DP_SECP192K1_ENABLED
#define MBEDTLS_ECP_DP_SECP224K1_ENABLED
#define MBEDTLS_ECP_DP_SECP256K1_ENABLED
#define MBEDTLS_ECP_DP_BP256R1_ENABLED
#define MBEDTLS_ECP_DP_BP384R1_ENABLED
#define MBEDTLS_ECP_DP_BP512R1_ENABLED
#define MBEDTLS_ECP_DP_CURVE25519_ENABLED
#define MBEDTLS_ECP_DP_CURVE448_ENABLED
#define MBEDTLS_ECP_NIST_OPTIM       // NIST optimizations
#define MBEDTLS_ECDSA_DETERMINISTIC  // Deterministic ECDSA (more secure)

// Key exchange
#define MBEDTLS_KEY_EXCHANGE_RSA_ENABLED
#define MBEDTLS_KEY_EXCHANGE_ECDHE_RSA_ENABLED
#define MBEDTLS_KEY_EXCHANGE_ECDHE_ECDSA_ENABLED
#define MBEDTLS_KEY_EXCHANGE_ECDH_ECDSA_ENABLED
#define MBEDTLS_KEY_EXCHANGE_ECDH_RSA_ENABLED

// PKCS
#define MBEDTLS_PKCS1_V15  // PKCS#1 v1.5 encoding
#define MBEDTLS_PKCS1_V21  // PKCS#1 v2.1 encoding

// TLS records
#define MBEDTLS_SSL_ALL_ALERT_MESSAGES  // Send alert records
#define MBEDTLS_SSL_RECORD_CHECKING     // Validate records

// TLS extensions
#define MBEDTLS_SSL_ENCRYPT_THEN_MAC        // TLS extension (RFC 7366)
#define MBEDTLS_SSL_EXTENDED_MASTER_SECRET  // TLS extension (RFC 7627)
#define MBEDTLS_SSL_MAX_FRAGMENT_LENGTH     // TLS extension (RFC 6066)
#define MBEDTLS_SSL_SERVER_NAME_INDICATION  // TLS extension (RFC 6066)
// MBEDTLS_SSL_TRUNCATED_HMAC was removed in Mbed TLS 3.0

// Protocols
#define MBEDTLS_SSL_PROTO_TLS1_2  // Enable TLS version 1.2

// X.509
#define MBEDTLS_X509_CHECK_KEY_USAGE           // Verify keyUsage extension
#define MBEDTLS_X509_CHECK_EXTENDED_KEY_USAGE  // Verify extendedKeyUsage
                                               // extension

/* Modules *******************************************************************/

// Ciphers
#define MBEDTLS_CIPHER_C  // Symmetric cipher generic code
#define MBEDTLS_AES_C     // AES
#define MBEDTLS_GCM_C     // Galois/Counter mode

// Parsers
#define MBEDTLS_ASN1_PARSE_C  // ASN1
#define MBEDTLS_PEM_PARSE_C   // PEM
#define MBEDTLS_PK_PARSE_C    // PK

// Hashing
#define MBEDTLS_MD_C        // MD generic code
#define MBEDTLS_MD5_C       // MD5
#define MBEDTLS_POLY1305_C  // Poly1305 MAC
#define MBEDTLS_SHA256_C    // SHA 256
#define MBEDTLS_SHA384_C    // SHA 384, what many public certificates use
#define MBEDTLS_SHA512_C    // SHA 512

// Elliptic curves
#define MBEDTLS_ECDH_C   // Diffie-Hellman
#define MBEDTLS_ECDSA_C  // Signing
#define MBEDTLS_ECP_C    // GF(p) implementation

// RSA
#define MBEDTLS_RSA_C  // RSA

// Public Key
#define MBEDTLS_PK_C      // Public key generic code
#define MBEDTLS_PKCS5_C   // PKCS#5
#define MBEDTLS_PKCS12_C  // PKCS#12

// SSL/TLS
#define MBEDTLS_SSL_TLS_C  // TLS generic code
#define MBEDTLS_SSL_CLI_C  // TLS client code

// X.509 certificates
#define MBEDTLS_X509_USE_C        // Core
#define MBEDTLS_X509_CRT_PARSE_C  // Certificate parsing

// Requirements
#define MBEDTLS_ENTROPY_C     // for ALTCP TLS
#define MBEDTLS_BIGNUM_C      // for define MBEDTLS_ECP_C, MBEDTLS_RSA_C,
                              // MBEDTLS_X509_USE_C
#define MBEDTLS_BASE64_C      // for MBEDTLS_PEM_PARSE_C
#define MBEDTLS_HMAC_DRBG_C   // for MBEDTLS_ECDSA_DETERMINISTIC
#define MBEDTLS_CTR_DRBG_C    // for MBEDTLS_AES_C
#define MBEDTLS_OID_C         // for MBEDTLS_RSA_C
#define MBEDTLS_ASN1_WRITE_C  // for MBEDTLS_ECDSA_C

// Debug
// TLS debug tracing is disabled: it floods the serial console and costs
// flash/latency. To debug a TLS handshake, uncomment both defines below.
// Do NOT gate them on _DEBUG: the SDK-built mbedTLS library objects do
// not see that macro (added after pico_sdk_init), and the two halves
// must agree on MBEDTLS_DEBUG_C or the link breaks.
// #define MBEDTLS_DEBUG_C        // Debug functions
// #define MBEDTLS_SSL_DEBUG_ALL  // Debug output

// #define MBEDTLS_MPI_MAX_SIZE 256 // Default might be 512 or more

// #undef MBEDTLS_MPI_MAX_SIZE
// #undef MBEDTLS_SSL_SESSION_TICKETS // Remove session tickets if unused
// #undef MBEDTLS_X509_ON_DEMAND_PARSING // Skip on-demand parsing

#endif
