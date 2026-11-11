# Evidence index

The eight owner screenshots supplied in this chat were visually reviewed. Redacted content was kept redacted.

Original images are private owner material. The written requirements capture their relevant behavior. Use the synthetic examples and local captures supplied here.

## Current service views

The current view captures use an isolated synthetic provider and actual Windows rendering. They establish visible controls/layout, not authenticated endpoint success.

- [Current profile](./evidence/current-profile.png)
- [Current wallet](./evidence/current-wallet.png)
- [Current facilities](./evidence/current-facilities.png)
- [Current library](./evidence/current-library.png)
- [Current rooms](./evidence/current-rooms.png)
- [Current fitness](./evidence/current-fitness.png)
- [Current notices](./evidence/current-notices.png)
- Campus card details is registered by the live-page extension. The default synthetic capture route rejected card with KeyError; fixture coverage for this live-only page needs completion. Its existing backend mapping was verified from source.

## Read-only source pointers

- [app/selection/scheduler.py](C:/Users/Qwer/Desktop/application/app/selection/scheduler.py)
- [english_ui/automation.py](C:/Users/Qwer/Desktop/application/english_ui/automation.py)
- [english_ui/registration.py](C:/Users/Qwer/Desktop/application/english_ui/registration.py)
- [english_ui/live.py](C:/Users/Qwer/Desktop/application/english_ui/live.py)
- [hello/profile.py](C:/Users/Qwer/Desktop/application/hello/profile.py)
- [card/campus_card.py](C:/Users/Qwer/Desktop/application/card/campus_card.py)
- [library/seats.py](C:/Users/Qwer/Desktop/application/library/seats.py)
- [fitness/score.py](C:/Users/Qwer/Desktop/application/fitness/score.py)
- [app/venues/venue.py](C:/Users/Qwer/Desktop/application/app/venues/venue.py)
- [jwxt/empty_room.py](C:/Users/Qwer/Desktop/application/jwxt/empty_room.py)
- [notification/source.py](C:/Users/Qwer/Desktop/application/notification/source.py)

Legacy UI references under C:/Users/Qwer/Desktop/Rea/mytoolbox/app include ProfileInterface.py, CampusCardInterface.py, VenueInterface.py, LibraryInterface.py, FitnessInterface.py, sub_interfaces/EmptyRoomInterface.py, sub_interfaces/NoticeInterface.py and sub_interfaces/NoticeSettingInterface.py. Runtime legacy navigation and request success beyond the supplied screenshots remain to be checked in the implementation verification.
