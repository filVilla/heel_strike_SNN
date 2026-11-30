// FIRMWARE DELLA CAVIGLIERA (Adafruit QT Py RP2040), 100 Hz
// Cosa fa: ogni 10 ms (100 Hz) legge accelerometro e giroscopio del BNO055 e la forza del tallone
//          (FSR tramite ADS1115) e manda una riga CSV via USB: tempo_us, acc_x/y/z, gyr_x/y/z, forza_V.
// Perche' cosi': con la misura di misura_ciclo.ino il ciclo completo del firmware a 50 Hz (angoli,
//          quaternione, lin, calibrazione) arriva a 10,5 ms anche con I2C a 400 kHz; leggendo solo
//          acc + gyr resta sotto 6,5 ms. La fusione resta attiva sul BNO055 (modalita' NDOF), ma i suoi
//          dati non vengono letti: il progetto usa solo i segnali grezzi.
// Ogni 60 s manda una riga "# ..." con il numero di cicli oltre 10 ms (il logger la stampa e non la salva).

#include <Wire.h>
#include <Adafruit_Sensor.h>
#include <Adafruit_BNO055.h>
#include <Adafruit_ADS1X15.h>

Adafruit_BNO055 bno = Adafruit_BNO055(55, 0x28, &Wire1);
Adafruit_ADS1115 ads;

const uint32_t PERIODO_US = 10000;        // 100 Hz
const uint32_t I2C_HZ = 400000;           // la libreria BNO055 su RP2040 imposta 50 kHz: va alzato dopo begin()
const uint32_t RAPPORTO_US = 60000000;    // ogni quanto mandare il conteggio dei cicli in ritardo

uint32_t prossimo = 0;
uint32_t ultimo_rapporto = 0;
uint32_t in_ritardo = 0;   // cicli durati piu' di un periodo
uint32_t saltati = 0;      // appuntamenti persi (il ciclo e' ripartito da adesso)

void setup() {
  Serial.begin(115200);
  while (!Serial) {}

  if (!bno.begin()) {
    while (1) { Serial.println("# ERRORE: BNO055 non trovato"); delay(1000); }
  }
  delay(1000);
  bno.setExtCrystalUse(true);

  // 0x48 e' l'indirizzo I2C dell'ADS1115, &Wire1 il bus a cui e' collegato (connettore STEMMA QT)
  if (!ads.begin(0x48, &Wire1)) {
    while (1) { Serial.println("# ERRORE: ADS1115 non trovato"); delay(1000); }
  }
  ads.setGain(GAIN_ONE);
  ads.setDataRate(RATE_ADS1115_860SPS);

  // Solo dopo bno.begin() e ads.begin(), altrimenti la libreria BNO055 lo riporta a 50 kHz
  Wire1.setClock(I2C_HZ);

  Serial.println("# pronto, firmware 100 Hz (tempo_us, acc, gyr, forza)");
  prossimo = micros();
  ultimo_rapporto = prossimo;
}

void loop() {
  if ((int32_t)(micros() - prossimo) < 0) return;
  uint32_t t = micros();
  prossimo += PERIODO_US;
  if ((int32_t)(t - prossimo) >= 0) {   // in ritardo di un periodo intero: si riparte da adesso
    prossimo = t + PERIODO_US;
    saltati++;
  }

  // Accelerazione in m/s^2 (gravita' compresa) e velocita' angolare in gradi/s, assi del sensore
  imu::Vector<3> acc = bno.getVector(Adafruit_BNO055::VECTOR_ACCELEROMETER);
  imu::Vector<3> gyr = bno.getVector(Adafruit_BNO055::VECTOR_GYROSCOPE);
  // Forza in volt: canale 0 dell'ADS1115
  float forza = ads.computeVolts(ads.readADC_SingleEnded(0));

  Serial.print(t);            Serial.print(',');   // microsecondi dall'accensione
  Serial.print(acc.x(), 3);   Serial.print(',');
  Serial.print(acc.y(), 3);   Serial.print(',');
  Serial.print(acc.z(), 3);   Serial.print(',');
  Serial.print(gyr.x(), 3);   Serial.print(',');
  Serial.print(gyr.y(), 3);   Serial.print(',');
  Serial.print(gyr.z(), 3);   Serial.print(',');
  Serial.println(forza, 3);

  if (micros() - t > PERIODO_US) in_ritardo++;

  if (t - ultimo_rapporto >= RAPPORTO_US) {
    ultimo_rapporto = t;
    Serial.print("# cicli oltre 10 ms: ");
    Serial.print(in_ritardo);
    Serial.print(", appuntamenti saltati: ");
    Serial.println(saltati);
  }
}
