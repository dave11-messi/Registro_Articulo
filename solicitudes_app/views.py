from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView 
from rest_framework.permissions import IsAuthenticated 

from .models import Solicitud, Revision
from .serializers import SolicitudSerializer, RevisionSerializer
# Asegúrate de que estos permisos existan en un archivo llamado permissions.py
from .permissions import IsSolicitanteOrReadOnly, IsAdminOrRevisor 


# ----------------------------------------------------
# A. ViewSet para Solicitudes
# ----------------------------------------------------
class SolicitudViewSet(viewsets.ModelViewSet):
    queryset = Solicitud.objects.all().order_by('-fecha_creacion')
    serializer_class = SolicitudSerializer
    permission_classes = [permissions.IsAuthenticated, IsSolicitanteOrReadOnly] 

    def get_queryset(self):
        # Permite a los staff/revisores ver TODAS las solicitudes
        if self.request.user.is_staff:
            return Solicitud.objects.all().order_by('-fecha_creacion')
        # Los solicitantes solo ven las suyas
        return self.queryset.filter(solicitante=self.request.user)

    def perform_create(self, serializer):
        """Asigna el usuario que realiza la petición como el solicitante."""
        serializer.save(solicitante=self.request.user)
    
    @action(detail=False, methods=['get'])
    def mis_solicitudes(self, request):
        """Devuelve una lista de solicitudes donde el usuario actual es el solicitante."""
        solicitudes = self.queryset.filter(solicitante=request.user).order_by('-fecha_creacion')
        serializer = self.get_serializer(solicitudes, many=True)
        return Response(serializer.data)
    
    # ----------------------------------------------------
    # Acción para añadir una revisión (solo Revisor/Admin)
    # ----------------------------------------------------
    @action(detail=True, methods=['post'], permission_classes=[permissions.IsAuthenticated, IsAdminOrRevisor])
    def add_revision(self, request, pk=None):
        """Crea una nueva revisión para la solicitud especificada y actualiza su estado."""
        
        try:
            solicitud = self.get_object() 
        except Solicitud.DoesNotExist:
            return Response({'detail': 'Solicitud no encontrada.'}, status=status.HTTP_404_NOT_FOUND)
            
        serializer = RevisionSerializer(data=request.data)
        if serializer.is_valid():
            
            # Asignar la solicitud y el revisor antes de guardar
            revision = serializer.save(revisor=request.user, solicitud=solicitud)
            
            # 3. Actualizar el estado de la Solicitud
            recomendacion = revision.recomendacion
            
            if recomendacion == 'APR':
                solicitud.estado = 'aprobada'
            elif recomendacion == 'RECH':
                solicitud.estado = 'rechazada'
            else:
                solicitud.estado = 'en_revision' 
                
            solicitud.save() 

            return Response(serializer.data, status=status.HTTP_201_CREATED)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    # ----------------------------------------------------
    # Acción para eliminar solicitudes finalizadas (aprobada o rechazada)
    # Endpoint: /api/v1/solicitudes/{id}/eliminar_finalizada/
    # NOTA: EL NOMBRE DEL ENDPOINT EN LA URL CAMBIA A 'eliminar_finalizada'
    # ----------------------------------------------------
    @action(detail=True, methods=['delete'], permission_classes=[permissions.IsAuthenticated, IsAdminOrRevisor], url_path='eliminar_finalizada')
    def eliminar_finalizada(self, request, pk=None):
        """Permite a un Admin/Revisor eliminar una solicitud SÓLO si está aprobada o rechazada."""
        try:
            solicitud = self.get_object()
        except Solicitud.DoesNotExist:
            return Response({'detail': 'Solicitud no encontrada.'}, status=status.HTTP_404_NOT_FOUND)

        # 1. Verificar el estado: Aprobada o Rechazada
        if solicitud.estado not in ['aprobada', 'rechazada']:
            return Response(
                {'detail': 'Solo se pueden eliminar solicitudes en estado "aprobada" o "rechazada".'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # 2. Eliminar
        solicitud.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ----------------------------------------------------
# C. ViewSet para Revisiones (solo lectura/listado)
# ----------------------------------------------------
class RevisionViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Revision.objects.all()
    serializer_class = RevisionSerializer
    permission_classes = [permissions.IsAdminUser]

# ----------------------------------------------------
# D. Vista para obtener la información del usuario
# ----------------------------------------------------
class UserInfoView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Devuelve el ID, username y el estado de staff del usuario actual."""
        return Response({
            'id': request.user.id,
            'username': request.user.username,
            'is_staff': request.user.is_staff,
            'email': request.user.email,
        })