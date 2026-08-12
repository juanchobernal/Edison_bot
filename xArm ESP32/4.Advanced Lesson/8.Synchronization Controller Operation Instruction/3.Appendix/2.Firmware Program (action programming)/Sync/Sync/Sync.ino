#include <SoftwareSerial.h>
#include <EEPROM.h>
#include "LobotServoController.h"
#include "LobotSerialServoControl.h"
#include "HWSerialModuleControl.h"
#include "I2Cdev.h"
#include "Wire.h"

#define BTH_RX 11
#define BTH_TX 12

#define SERVO_SERIAL_RX 10
#define SERVO_SERIAL_TX 3
#define SERVO_SERIAL_RX_CON 4
#define SERVO_SERIAL_TX_CON 2

#define LED         6
#define KEY1        8
#define KEY2        7
#define LED_ON      0
#define LED_OFF     1

#define   SERVO_TYPE_PWM      0
#define   SERVO_TYPE_BUS      1


//uint8_t WorkMode = MODE_Tankbot;


SoftwareSerial Bth(BTH_RX, BTH_TX);
LobotServoController lsc(Bth);


SoftwareSerial ServoSerial(SERVO_SERIAL_RX, SERVO_SERIAL_TX);

HWSerialModuleControl sync(ServoSerial,SERVO_SERIAL_RX_CON,SERVO_SERIAL_TX_CON,1);


#define PROGRAM_ACTIONS_COUNT_MAX   50
bool ProgramMode = false;
bool ProgramActionGroupJustHaveRun = false;
int16_t ProgramActionGroup[PROGRAM_ACTIONS_COUNT_MAX][7];
uint8_t ProgramActionsCount = 0;

void ProgramActionsAdd(){
  int16_t pos[7];
//  sync.getSyncPositionAll(pos);
  for(uint8_t i=1;i<=6;i++){
    for(uint8_t n=0;n<6;n++){
      pos[i] = sync.getSyncPosition(i);
      if(pos[i] >= 0)
        break;
    }
  }
  for(uint8_t i=1;i<=6;i++){
    ProgramActionGroup[ProgramActionsCount][i] = pos[i];
  }
  ProgramActionsCount++;
}
void ProgramActionGroupSave(){
  uint16_t n = ProgramActionsCount*7*2;
  if(ProgramActionsCount){
    EEPROM.write(0, ProgramActionsCount);
    for(uint16_t i = 0; i < n; i++){
      EEPROM.write(i+1, ((uint8_t*)ProgramActionGroup)[i]);
    }
  }
}
void ProgramActionGroupRead(){
  
  if(ProgramActionsCount == 0){
    if(EEPROM.read(0) <= PROGRAM_ACTIONS_COUNT_MAX)
      ProgramActionsCount = EEPROM.read(0);
    else
      return;
      
    uint16_t n = ProgramActionsCount*7*2;
    for(uint16_t i = 0; i < n; i++){
      ((uint8_t*)ProgramActionGroup)[i] = EEPROM.read(i+1);
    }
  }
}

void ProgramActionGroupClear(){
  ProgramActionsCount = 0;
}

void ProgramActionGroupRun(bool forever){
  uint32_t time_last;
  if(ProgramActionsCount){
    do{
      for(uint8_t num = 0;num<ProgramActionsCount;num++){
        arm_control(1000,ProgramActionGroup[num]);
        time_last = millis();
        while(millis()-time_last<1000){
          if(digitalRead(KEY1) == 0){
            delay(60);
            if(digitalRead(KEY1) == 0){
              ProgramActionGroupJustHaveRun = true;
              return;
            }
          }
        }
      }
    }while(forever);
    ProgramActionGroupJustHaveRun = true;
  }
}

void setup() {
  // put your setup code here, to run once:
  Serial.begin(115200);
  sync.OnInit();

  //蓝牙配置
  Bth.begin(9600);
  delay(600);
  Bth.print("AT+ROLE=M");  //蓝牙配置为主模式
//  delay(100);
//  Bth.print("AT+RESET");  //软重启蓝牙模块
  delay(250);

//  sync.setSyncID(6);//设置模块ID，群发设置，请一次只连接一个模块。

  pinMode(LED,OUTPUT);
  pinMode(KEY1, INPUT_PULLUP);
  pinMode(KEY2, INPUT_PULLUP);

}

void loop() {
  static int16_t pos[7],posLast[7];
  sync.getSyncPositionAll(pos);
  if(ProgramActionGroupJustHaveRun){
    for(uint8_t i=1; i<=6;i++){
      if(posLast[i] > 0 && pos[i] > 0){
        if(abs(posLast[i] - pos[i]) > 6){
          //动作组运行之后需要一定幅度的扭动同步器才能生效实时控制模式
          ProgramActionGroupJustHaveRun = false;
          break;
        }
      }
    }
  }else{
    arm_control(20,pos);
  }
  for(uint8_t i=1; i<=6;i++){
    posLast[i] = pos[i];
  }
  
//  car_control();

  KeyHandle();
  LedHandle();

}

int16_t PosConvert(int16_t pos, uint8_t servo_type = SERVO_TYPE_BUS, int16_t middle_pos = 500, bool flip = false, float rate = 1.0, uint16_t offset = 0)
{
  float p = middle_pos + (pos - middle_pos)*rate + offset;
  int16_t pp = int16_t(p);
  if(servo_type == SERVO_TYPE_BUS){
    if(pp<0)pp = 0;
    else if(pp>1000)pp = 1000;
    if(flip)
      return 1000 - int16_t(pp);
    return int16_t(pp);
  }else if(servo_type == SERVO_TYPE_PWM){
    if(pp<400)pp = 400;
    else if(pp>2600)pp = 2600;
    if(flip)
      return 3000 - int16_t(pp);
    return int16_t(pp);
  }
}


void arm_control(uint16_t t, int16_t* pos)
{
  
  for(uint8_t i=1; i<=6;i++)
  {
    Serial.print(pos[i]);
    Serial.print("\t");
    if(pos[i] >= 0)
    {
      if(i == 1){
        lsc.moveServo(i, PosConvert(pos[i], SERVO_TYPE_BUS, 500, true, 4, -230), t);
      }else if(i == 4){
          lsc.moveServo(i, PosConvert(pos[i], SERVO_TYPE_BUS, 500, false, 1.0), t);
      }else if(i == 5){
        lsc.moveServo(i, PosConvert(pos[i], SERVO_TYPE_BUS, 500, false, 1.0), t);
      }else{
        lsc.moveServo(i, PosConvert(pos[i], SERVO_TYPE_BUS, 500), t);
      }
    }
  }
  Serial.println(" ");
}

//具体向小车发送数据
void car_control()
{
  uint16_t x,y;
  byte left, right;
  x = analogRead(A2);
  y = analogRead(A3);
  if(y <= 5){
    left = 80,right = 80;
    Serial.print("1 ");
  }
  else if(y > 900){
    left = -80,right = -80;
    Serial.print("2 ");
  }
  else if(x <= 5){
    left = 80,right = -80;
    Serial.print("4 ");
  }
  else if(x > 900){
    left = -80,right = 80;
    Serial.print("3 ");
  }
  else
    left = 0,right = 0;
    
  byte buf[10];
  buf[0] = buf[1] = 0x55;
  buf[2] = 0x04;
  buf[3] = 0x32;
  buf[4] = (byte)left;
  buf[5] = (byte)right;
  Bth.write(buf, 6);
}



void KeyHandle()
{
  static uint32_t time_count = 0;
  static uint16_t time_key1 = 0, time_key2 = 0;                        

  if(millis()-time_count > 100){
    time_count = millis();
    if(digitalRead(KEY1) == 1){
      if(time_key1 >= 1 && time_key1 <= 6){
        time_key1 = 0;
        
        ////////////////user_code/////////////////
        if(ProgramMode){
          digitalWrite(LED, LED_OFF);
          ProgramActionsAdd();
          delay(60);
        }
          
        //////////////////////////////////////////
      }
      else
        time_key1 = 0;
    }
    else{
      time_key1 += 1;
      if(time_key1 == 10){
        
        ////////////////user_code/////////////////
        if(ProgramMode){
          ProgramMode = false;
          ProgramActionGroupSave();
        }
        else{
          ProgramMode = true;
          ProgramActionGroupClear();
        }
          
        //////////////////////////////////////////

      }
    }

    if(digitalRead(KEY2) == 1){
      if(time_key2 >= 1 && time_key2 <= 6){
        time_key2 = 0;
        
        ////////////////user_code/////////////////
        if(ProgramMode == false){
          ProgramActionGroupRead();
          ProgramActionGroupRun(false);
        }
        //////////////////////////////////////////
      }
      else
        time_key2 = 0;
    }
    else{
      time_key2 += 1;
      if(time_key2 == 10){
        ////////////////user_code/////////////////
        if(ProgramMode == false){
          ProgramActionGroupRead();
          ProgramActionGroupRun(true);
        }
        //////////////////////////////////////////
      }
    }

    
  }
}

void LedHandle()
{
  static uint32_t time_count = 0;
  if(millis()-time_count > 500){
    time_count = millis();

    if(ProgramMode)
      digitalWrite(LED, LED_ON);
    else
      digitalWrite(LED, LED_OFF);
    
  }
}
